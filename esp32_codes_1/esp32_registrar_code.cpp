
/*
 * Library Register System - ESP32-WROOM firmware
 *
 * Hardware assumed:
 *   ESP32-WROOM (Bluetooth Classic capable)
 *   MFRC522 RC522 NFC reader (SPI)
 *   DS3231 RTC (I2C)
 *   microSD module (SPI)
 *
 * Libraries (Arduino Library Manager):
 *   MFRC522 by GithubCommunity
 *   RTClib by Adafruit
 *   SD and SPI (ESP32 Arduino core)
 *   BluetoothSerial (ESP32 Arduino core)
 *
 * NFC card format:
 *   NFC Forum Type 2 stickers (NXP MIFARE Ultralight / NTAG213 family,
 *   ISO 14443-3A, SAK 0x00), writable, no key needed.
 *   Visitor fields are stored ON the card, not in a UID lookup table.
 *   The 96-byte record uses user pages 4-27 (24 pages x 4 bytes); NTAG213
 *   has user pages 4-39, so the lock/config pages after them are never touched.
 *   Writing a card replaces any NDEF data on it.
 *   Card contents: USN/Roll No, name, department, year, visitor type.
 *
 * USB Serial registration command:
 *   WRITE|USN|Name|Department|Year|VisitorType
 * Example:
 *   WRITE|4SF23CS001|Asha Rao|CSE|2|STUDENT
 * Hold the card near the reader while issuing WRITE.
 *
 * Bluetooth protocol (matches Python backend):
 *   PING\n -> PONG|LibraryRegister-ESP32|1\n
 *   LIST\n -> FILE|DD_MM_YYYY.csv|size\n ... END\n
 *   GET|DD_MM_YYYY.csv\n -> DATA|filename|size\n followed by exactly size raw bytes.
 *
 * CSV columns:
 *   roll no/usn no,name,department,year,visitor_type,date,in_time,out_time
 *
 * Behaviour:
 *   First scan today creates a row with in_time and blank out_time.
 *   Next scan today fills out_time. A later scan starts a new visit.
 *   30-second per-card cooldown prevents repeated reads.
 */

#include <Arduino.h>
#include <SPI.h>
#include <SD.h>
#include <Wire.h>
#include <RTClib.h>
#include <MFRC522.h>
#include <BluetoothSerial.h>
#include <ctype.h>

// --------------------------- Pin configuration ---------------------------
static constexpr uint8_t RFID_SS_PIN  = 5;
static constexpr uint8_t RFID_RST_PIN = 22;
static constexpr uint8_t SD_CS_PIN    = 4;   // Change if your SD module uses another CS pin.
static constexpr int I2C_SDA_PIN      = 21;
static constexpr int I2C_SCL_PIN      = 26;

// VSPI defaults on a classic ESP32-WROOM: SCK=18, MISO=19, MOSI=23.
// RC522 and SD share SPI but have separate CS pins.

static constexpr uint32_t CARD_COOLDOWN_MS = 30000UL;
static constexpr char DEVICE_NAME[] = "LibraryRegister-ESP32";
static constexpr char CSV_HEADER[] =
  "roll no/usn no,name,department,year,visitor_type,date,in_time,out_time\n";

MFRC522 rfid(RFID_SS_PIN, RFID_RST_PIN);
RTC_DS3231 rtc;
BluetoothSerial SerialBT;

bool sdReady = false;
bool rtcReady = false;

// ------------------------------ Card record ------------------------------
#pragma pack(push, 1)
struct VisitorCard {
  char magic[4];       // "LIBR"
  uint8_t version;     // 1
  char usn[17];        // 16 chars + NUL
  char name[25];       // 24 chars + NUL
  char department[13]; // 12 chars + NUL
  char year[5];        // 4 chars + NUL
  char visitorType[13];// 12 chars + NUL
  uint8_t reserved[18];
};
#pragma pack(pop)
static_assert(sizeof(VisitorCard) == 96, "VisitorCard must occupy 24 Type 2 pages");

// Type 2 tag layout: 4-byte pages; user memory starts at page 4.
static constexpr byte CARD_FIRST_PAGE = 4;
static constexpr byte CARD_PAGE_SIZE = 4;
static constexpr byte CARD_PAGE_COUNT = sizeof(VisitorCard) / CARD_PAGE_SIZE;   // 24
static constexpr byte CARD_READ_SIZE = 16;   // one READ returns 4 pages
static_assert(sizeof(VisitorCard) % CARD_READ_SIZE == 0, "record must be whole 16-byte reads");

struct RecentCard {
  String uid;
  uint32_t seenAt;
};
RecentCard recentCards[20];
size_t recentCount = 0;

// ------------------------------- Utilities --------------------------------
String twoDigits(int value) {
  return (value < 10 ? "0" : "") + String(value);
}

String dateString(const DateTime &now) {
  return twoDigits(now.day()) + "_" + twoDigits(now.month()) + "_" + String(now.year());
}

String isoDate(const DateTime &now) {
  return String(now.year()) + "-" + twoDigits(now.month()) + "-" + twoDigits(now.day());
}

String timeString(const DateTime &now) {
  return twoDigits(now.hour()) + ":" + twoDigits(now.minute()) + ":" + twoDigits(now.second());
}

String dailyFilename(const DateTime &now) {
  return "/" + dateString(now) + ".csv";
}

String cardUidString() {
  String value;
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) value += '0';
    value += String(rfid.uid.uidByte[i], HEX);
  }
  value.toUpperCase();
  return value;
}

bool isCooldown(const String &uid) {
  const uint32_t now = millis();
  for (size_t i = 0; i < recentCount; ++i) {
    if (recentCards[i].uid == uid && (uint32_t)(now - recentCards[i].seenAt) < CARD_COOLDOWN_MS) {
      return true;
    }
  }
  return false;
}

void rememberCard(const String &uid) {
  const uint32_t now = millis();
  for (size_t i = 0; i < recentCount; ++i) {
    if (recentCards[i].uid == uid) {
      recentCards[i].seenAt = now;
      return;
    }
  }
  if (recentCount < 20) {
    recentCards[recentCount++] = {uid, now};
  } else {
    size_t oldest = 0;
    for (size_t i = 1; i < 20; ++i) {
      if ((uint32_t)(now - recentCards[i].seenAt) > (uint32_t)(now - recentCards[oldest].seenAt)) oldest = i;
    }
    recentCards[oldest] = {uid, now};
  }
}

String csvEscape(const String &input) {
  String out = "\"";
  for (size_t i = 0; i < input.length(); ++i) {
    if (input[i] == '"') out += "\"\"";
    else out += input[i];
  }
  out += '"';
  return out;
}

// Parse one CSV line, including quoted commas and doubled quotes.
int parseCsvLine(const String &line, String fields[], int maxFields) {
  int count = 0;
  String field;
  bool quoted = false;
  for (size_t i = 0; i < line.length(); ++i) {
    char c = line[i];
    if (c == '"') {
      if (quoted && i + 1 < line.length() && line[i + 1] == '"') {
        field += '"'; ++i;
      } else quoted = !quoted;
    } else if (c == ',' && !quoted) {
      if (count < maxFields) fields[count++] = field;
      field = "";
    } else field += c;
  }
  if (count < maxFields) fields[count++] = field;
  return count;
}

bool safeField(const String &s, size_t maxLen) {
  if (s.length() == 0 || s.length() > maxLen) return false;
  for (size_t i = 0; i < s.length(); ++i) {
    if (s[i] == '\n' || s[i] == '\r' || s[i] == '|') return false;
  }
  return true;
}

// ------------------------------ NFC access --------------------------------
// The stickers are NFC Forum Type 2 (Ultralight/NTAG): no authentication,
// READ returns 16 bytes (4 pages), WRITE stores one 4-byte page.
bool isType2Tag() {
  MFRC522::PICC_Type type = rfid.PICC_GetType(rfid.uid.sak);
  if (type != MFRC522::PICC_TYPE_MIFARE_UL) {
    Serial.print(F("Unsupported tag type: "));
    Serial.println(rfid.PICC_GetTypeName(type));
    Serial.println(F("Use NFC Forum Type 2 stickers (MIFARE Ultralight / NTAG213)."));
    return false;
  }
  return true;
}

bool readVisitorCard(VisitorCard &record) {
  if (!isType2Tag()) return false;
  uint8_t *destination = reinterpret_cast<uint8_t *>(&record);
  for (byte offset = 0; offset < sizeof(VisitorCard); offset += CARD_READ_SIZE) {
    byte page = CARD_FIRST_PAGE + offset / CARD_PAGE_SIZE;
    byte buffer[18];   // 16 data bytes + 2 CRC bytes
    byte size = sizeof(buffer);
    MFRC522::StatusCode status = rfid.MIFARE_Read(page, buffer, &size);
    if (status != MFRC522::STATUS_OK) {
      Serial.print(F("NFC read failed: "));
      Serial.println(rfid.GetStatusCodeName(status));
      return false;
    }
    memcpy(destination + offset, buffer, CARD_READ_SIZE);
  }

  if (memcmp(record.magic, "LIBR", 4) != 0 || record.version != 1) return false;
  record.usn[16] = '\0';
  record.name[24] = '\0';
  record.department[12] = '\0';
  record.year[4] = '\0';
  record.visitorType[12] = '\0';
  return safeField(record.usn, 16) && safeField(record.name, 24) &&
         safeField(record.department, 12) && safeField(record.year, 4) &&
         safeField(record.visitorType, 12);
}

// Page 3 is the Capability Container; byte 2 is the data area size / 8
// (0x12 = 144 bytes on NTAG213, 0x06 = 48 bytes on plain Ultralight).
bool hasRoomForRecord() {
  byte buffer[18];
  byte size = sizeof(buffer);
  if (rfid.MIFARE_Read(3, buffer, &size) != MFRC522::STATUS_OK) {
    Serial.println(F("Could not read the sticker's size."));
    return false;
  }
  uint16_t capacity = (uint16_t)buffer[2] * 8;
  if (capacity < sizeof(VisitorCard)) {
    Serial.print(F("Sticker too small: "));
    Serial.print(capacity);
    Serial.println(F(" bytes, need 96. Use NTAG213 or larger."));
    return false;
  }
  return true;
}

bool writeVisitorCard(const VisitorCard &record) {
  if (!isType2Tag() || !hasRoomForRecord()) return false;
  const uint8_t *source = reinterpret_cast<const uint8_t *>(&record);
  // Page 0 holds the "LIBR" marker. Blank it first and write it last, so a sticker
  // pulled away part-way reads as empty instead of a mix of old and new details.
  byte blankPage[CARD_PAGE_SIZE] = {0, 0, 0, 0};
  MFRC522::StatusCode blanked =
      rfid.MIFARE_Ultralight_Write(CARD_FIRST_PAGE, blankPage, CARD_PAGE_SIZE);
  if (blanked != MFRC522::STATUS_OK) {
    Serial.print(F("NFC write failed at page "));
    Serial.print(CARD_FIRST_PAGE);
    Serial.print(F(": "));
    Serial.println(rfid.GetStatusCodeName(blanked));
    return false;
  }
  for (byte n = 1; n <= CARD_PAGE_COUNT; ++n) {
    byte i = n % CARD_PAGE_COUNT;   // pages 1..23, then page 0 last
    byte buffer[CARD_PAGE_SIZE];
    memcpy(buffer, source + i * CARD_PAGE_SIZE, CARD_PAGE_SIZE);
    MFRC522::StatusCode status =
        rfid.MIFARE_Ultralight_Write(CARD_FIRST_PAGE + i, buffer, CARD_PAGE_SIZE);
    if (status != MFRC522::STATUS_OK) {
      Serial.print(F("NFC write failed at page "));
      Serial.print(CARD_FIRST_PAGE + i);
      Serial.print(F(": "));
      Serial.println(rfid.GetStatusCodeName(status));
      return false;
    }
  }

  // Read back and compare so a sticker pulled away mid-write is reported.
  VisitorCard check{};
  if (!readVisitorCard(check) || memcmp(&check, &record, sizeof(VisitorCard)) != 0) {
    Serial.println(F("NFC verify failed: keep the sticker on the reader and write again."));
    return false;
  }
  return true;
}

bool waitForCard(uint32_t timeoutMs) {
  uint32_t start = millis();
  while ((uint32_t)(millis() - start) < timeoutMs) {
    if (rfid.PICC_IsNewCardPresent() && rfid.PICC_ReadCardSerial()) return true;
    delay(30);
  }
  return false;
}

void finishCardSession() {
  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
}

// ------------------------------- CSV log ----------------------------------
// If power was lost while a day's file was being replaced, bring the old copy back.
void restoreDailyFile(const String &path) {
  String backupPath = path + ".bak";
  if (!SD.exists(path) && SD.exists(backupPath)) SD.rename(backupPath, path);
}

void restoreInterruptedFiles() {
  File root = SD.open("/");
  if (!root) return;
  String pending[8];
  int count = 0;
  File entry = root.openNextFile();
  while (entry) {
    String name = String(entry.name());
    int slash = name.lastIndexOf('/');
    if (slash >= 0) name = name.substring(slash + 1);
    if (!entry.isDirectory() && name.endsWith(".csv.bak") && count < 8) {
      pending[count++] = "/" + name.substring(0, name.length() - 4);
    }
    entry.close();
    entry = root.openNextFile();
  }
  root.close();
  for (int i = 0; i < count; ++i) restoreDailyFile(pending[i]);
}

bool ensureDailyFile(const String &path) {
  restoreDailyFile(path);
  if (SD.exists(path)) return true;
  File file = SD.open(path, FILE_WRITE);
  if (!file) return false;
  file.print(CSV_HEADER);
  file.close();
  return true;
}

bool recordVisit(const VisitorCard &visitor) {
  if (!sdReady || !rtcReady) {
    Serial.println(F("Cannot record: SD or RTC is unavailable."));
    return false;
  }

  DateTime now = rtc.now();
  String path = dailyFilename(now);
  if (!ensureDailyFile(path)) {
    Serial.println(F("Could not create/open daily CSV."));
    return false;
  }

  // Read existing file and locate the most recent open visit for this USN today.
  File input = SD.open(path, FILE_READ);
  if (!input) return false;
  String currentLine;
  String targetUSN = String(visitor.usn);
  String targetDate = isoDate(now);
  String latestOpenLine;
  size_t lineStart = 0;
  size_t latestOpenStart = 0;
  int lastByte = '\n';

  while (input.available()) {
    int ch = input.read();
    if (ch != -1) lastByte = ch;
    if (ch == '\n' || ch == -1) {
      String fields[8];
      int n = parseCsvLine(currentLine, fields, 8);
      if (n >= 8 && fields[0] == targetUSN && fields[5] == targetDate && fields[7].length() == 0) {
        latestOpenLine = currentLine;
        latestOpenStart = lineStart;
      }
      currentLine = "";
      lineStart = input.position();
    } else if (ch != '\r') currentLine += (char)ch;
  }
  if (currentLine.length()) {
    String fields[8];
    int n = parseCsvLine(currentLine, fields, 8);
    if (n >= 8 && fields[0] == targetUSN && fields[5] == targetDate && fields[7].length() == 0) {
      latestOpenLine = currentLine;
      latestOpenStart = lineStart;
    }
  }
  input.close();

  if (latestOpenLine.length()) {
    String fields[8];
    if (parseCsvLine(latestOpenLine, fields, 8) >= 8) {
      // Rebuild file replacing only the matching line; use a temporary file.
      fields[7] = timeString(now);
      String replacement;
      for (int i = 0; i < 8; ++i) {
        if (i) replacement += ',';
        replacement += csvEscape(fields[i]);
      }
      String tempPath = path + ".tmp";
      String backupPath = path + ".bak";
      SD.remove(tempPath);
      File src = SD.open(path, FILE_READ);
      File dst = SD.open(tempPath, FILE_WRITE);
      if (!src || !dst) { if (src) src.close(); if (dst) dst.close(); return false; }
      size_t pos = 0;
      String line;
      bool replaced = false;
      bool wroteAll = true;
      auto put = [&](const String &text) {
        if (dst.println(text) < (size_t)text.length()) wroteAll = false;
      };
      while (src.available()) {
        int ch = src.read();
        if (ch == '\n' || ch == -1) {
          if (!replaced && pos == latestOpenStart) {
            put(replacement);
            replaced = true;
          } else {
            put(line);
          }
          line = "";
          pos = src.position();
        } else if (ch != '\r') line += (char)ch;
      }
      if (line.length()) {
        if (!replaced && pos == latestOpenStart) {
          put(replacement);
          replaced = true;
        } else {
          put(line);
        }
      }
      src.close(); dst.close();
      if (!replaced || !wroteAll) {
        if (!wroteAll) Serial.println(F("CHECK-OUT failed: could not write to the SD card."));
        SD.remove(tempPath);
        return false;
      }
      // Keep the old file until the new one is in place.
      SD.remove(backupPath);
      if (!SD.rename(path, backupPath)) { SD.remove(tempPath); return false; }
      if (!SD.rename(tempPath, path)) {
        SD.rename(backupPath, path);
        SD.remove(tempPath);
        return false;
      }
      SD.remove(backupPath);
      Serial.println(F("CHECK-OUT recorded."));
      return true;
    }
  }

  File output = SD.open(path, FILE_APPEND);
  if (!output) return false;
  String row = csvEscape(visitor.usn) + "," + csvEscape(visitor.name) + "," +
               csvEscape(visitor.department) + "," + csvEscape(visitor.year) + "," +
               csvEscape(visitor.visitorType) + "," + csvEscape(targetDate) + "," +
               csvEscape(timeString(now)) + ",\"\"";
  if (lastByte != '\n') output.print("\n");
  size_t written = output.println(row);
  output.close();
  if (written < (size_t)row.length()) {
    Serial.println(F("CHECK-IN failed: could not write to the SD card."));
    return false;
  }
  Serial.println(F("CHECK-IN recorded."));
  return true;
}

// --------------------------- Bluetooth protocol --------------------------
bool validDailyFilename(const String &name) {
  if (name.length() != 14 || !name.endsWith(".csv")) return false;
  for (int i = 0; i < 10; ++i) {
    if (i == 2 || i == 5) { if (name[i] != '_') return false; }
    else if (!isDigit(name[i])) return false;
  }
  return true;
}

void bluetoothList() {
  File root = SD.open("/");
  if (!root) { SerialBT.println("END"); return; }
  File entry = root.openNextFile();
  while (entry) {
    if (!entry.isDirectory()) {
      String name = String(entry.name());
      int slash = name.lastIndexOf('/');
      if (slash >= 0) name = name.substring(slash + 1);
      if (validDailyFilename(name)) {
        SerialBT.print("FILE|");
        SerialBT.print(name);
        SerialBT.print('|');
        SerialBT.println((uint32_t)entry.size());
      }
    }
    entry.close();
    entry = root.openNextFile();
  }
  root.close();
  SerialBT.println("END");
}

void bluetoothGet(const String &filename) {
  if (!validDailyFilename(filename)) {
    SerialBT.println("ERROR|INVALID_FILENAME");
    return;
  }
  String path = "/" + filename;
  File file = SD.open(path, FILE_READ);
  if (!file) {
    SerialBT.println("ERROR|NOT_FOUND");
    return;
  }
  uint32_t size = file.size();
  SerialBT.print("DATA|");
  SerialBT.print(filename);
  SerialBT.print('|');
  SerialBT.println(size);
  // Header line is followed by exactly size raw bytes.
  uint8_t buffer[128];
  while (file.available()) {
    size_t n = file.read(buffer, sizeof(buffer));
    if (n) SerialBT.write(buffer, n);
  }
  file.close();
}

void handleBluetoothCommand(const String &command) {
  if (command == "PING") {
    SerialBT.println("PONG|LibraryRegister-ESP32|1");
  } else if (command == "LIST") {
    if (sdReady) bluetoothList(); else SerialBT.println("END");
  } else if (command.startsWith("GET|")) {
    bluetoothGet(command.substring(4));
  } else {
    SerialBT.println("ERROR|UNKNOWN_COMMAND");
  }
}

void pollBluetooth() {
  static String command;
  while (SerialBT.available()) {
    char c = (char)SerialBT.read();
    if (c == '\n') {
      command.trim();
      if (command.length()) handleBluetoothCommand(command);
      command = "";
    } else if (c != '\r' && command.length() < 100) command += c;
  }
}

// -------------------------- USB card registration ------------------------
void writeCardFromSerial(const String &line) {
  String values[6];
  int valueCount = 0;
  int start = 0;
  for (int i = 0; i <= line.length(); ++i) {
    if (i == line.length() || line[i] == '|') {
      if (valueCount < 6) values[valueCount] = line.substring(start, i);
      ++valueCount;
      start = i + 1;
    }
  }
  if (valueCount != 6 || values[0] != "WRITE") {
    Serial.println(F("Usage: WRITE|USN|Name|Department|Year|VisitorType"));
    return;
  }
  if (!safeField(values[1], 16) || !safeField(values[2], 24) ||
      !safeField(values[3], 12) || !safeField(values[4], 4) ||
      !safeField(values[5], 12)) {
    Serial.println(F("Invalid field: check lengths and avoid | or newlines."));
    return;
  }
  Serial.println(F("Hold a writable NFC sticker (Type 2 / NTAG213) on the reader within 10 seconds..."));
  if (!waitForCard(10000)) {
    Serial.println(F("No card detected."));
    return;
  }
  VisitorCard record{};
  memcpy(record.magic, "LIBR", 4);
  record.version = 1;
  values[1].toCharArray(record.usn, sizeof(record.usn));
  values[2].toCharArray(record.name, sizeof(record.name));
  values[3].toCharArray(record.department, sizeof(record.department));
  values[4].toCharArray(record.year, sizeof(record.year));
  values[5].toCharArray(record.visitorType, sizeof(record.visitorType));
  bool ok = writeVisitorCard(record);
  finishCardSession();
  Serial.println(ok ? F("Card registration successful.") : F("Card write failed. Check it is a writable Type 2 sticker (not read-only)."));
}

void pollUsbSerial() {
  static String line;
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      line.trim();
      if (line.startsWith("WRITE|")) writeCardFromSerial(line);
      else if (line == "STATUS") {
        Serial.printf("SD=%s RTC=%s Bluetooth=%s\n", sdReady ? "OK" : "FAIL", rtcReady ? "OK" : "FAIL", "LibraryRegister-ESP32");
      }
      line = "";
    } else if (c != '\r' && line.length() < 120) line += c;
  }
}

// ------------------------------- Main loop --------------------------------
void scanForVisitor() {
  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) return;
  String uid = cardUidString();
  if (isCooldown(uid)) {
    finishCardSession();
    return;
  }

  VisitorCard visitor{};
  bool valid = readVisitorCard(visitor);
  if (!valid) {
    Serial.print(F("Unknown/invalid card. UID="));
    Serial.println(uid);
    finishCardSession();
    rememberCard(uid);
    return;
  }

  Serial.print(F("Visitor: "));
  Serial.print(visitor.name);
  Serial.print(F(" | USN: "));
  Serial.println(visitor.usn);
  // Start the cooldown only if the visit was saved, so a failed write
  // (e.g. SD error) lets the visitor tap again right away.
  if (recordVisit(visitor)) rememberCard(uid);
  finishCardSession();
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println();
  Serial.println(F("Library Register ESP32 starting..."));


  SPI.begin(18, 19, 23);
  pinMode(RFID_SS_PIN, OUTPUT);
  pinMode(SD_CS_PIN, OUTPUT);
  digitalWrite(RFID_SS_PIN, HIGH);
  digitalWrite(SD_CS_PIN, HIGH);

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  rtcReady = rtc.begin();
  if (rtcReady) {
    if (rtc.lostPower()) {
      Serial.println(F("RTC lost power. Set its time from compile time."));
      rtc.adjust(DateTime(F(__DATE__), F(__TIME__)));
    }
    Serial.println(F("DS3231 ready."));
  } else Serial.println(F("WARNING: DS3231 not detected."));

  sdReady = SD.begin(SD_CS_PIN, SPI);
  Serial.println(sdReady ? F("microSD ready.") : F("WARNING: microSD initialisation failed."));
  if (sdReady) restoreInterruptedFiles();

  rfid.PCD_Init();
  delay(4);
  Serial.println(F("RC522 initialised."));

  if (SerialBT.begin(DEVICE_NAME)) Serial.println(F("Bluetooth Classic ready: LibraryRegister-ESP32"));
  else Serial.println(F("WARNING: Bluetooth start failed."));

  Serial.println(F("Ready. Scan a registered NFC card."));
  Serial.println(F("Register card over USB Serial: WRITE|USN|Name|Department|Year|VisitorType"));
}

void loop() {
  pollUsbSerial();
  pollBluetooth();
  scanForVisitor();
  delay(10);
}
