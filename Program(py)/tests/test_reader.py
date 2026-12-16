"""Run the sketch's scan logic with a simulated reader, SD result and clock."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SKETCH = Path(__file__).resolve().parents[2] / "esp32_codes_1" / "esp32_codes_1.ino"


@unittest.skipUnless(shutil.which("g++"), "requires a host C++ compiler")
class ReaderTests(unittest.TestCase):
    def test_scan_and_registration_guards(self):
        # Keep the Arduino sketch self-contained. Compile the real functions with
        # their hardware dependencies replaced, so CI doesn't need an Arduino core.
        sketch = SKETCH.read_text(encoding="utf-8")

        def section(start, end):
            index = sketch.index(start)
            return sketch[index:sketch.index(end, index)]

        code = MOCKS + "".join((
            section("static constexpr uint32_t CARD_COOLDOWN_MS", "static constexpr char DEVICE_NAME"),
            section("struct RecentCard", "String twoDigits"),
            section("bool canLogCard", "String csvEscape"),
            section("bool safeField", "bool isType2Tag"),
            section("void scanForVisitor", "void setup"),
        )) + SCENARIOS
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "scan.cpp"
            binary = Path(tmp) / "scan.exe"
            source.write_text(code, encoding="utf-8")
            subprocess.run(["g++", "-std=c++17", str(source), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)


MOCKS = r"""
#include <cassert>
#include <cctype>
#include <cstdint>
#include <cstring>
#include <string>
using String = std::string;
using std::size_t;
using byte = uint8_t;
#define F(s) s
uint32_t now = UINT32_MAX - 5000;
uint32_t millis() { return now; }
struct VisitorCard { const char *name = "Sample", *usn = "ID"; };
struct {
  struct { byte size = 7; byte uidByte[10] = {}; } uid;
  bool PICC_IsNewCardPresent() { return true; }
  bool PICC_ReadCardSerial() { return true; }
} rfid;
struct {
  template<class T> void print(const T&) {}
  template<class T> void println(const T&) {}
} Serial;
String cardUidString() { return "test"; }
bool valid = false, canSave = false;
unsigned writes = 0;
bool readVisitorCard(VisitorCard&) { return valid; }
bool recordVisit(const VisitorCard&) { ++writes; return canSave; }
void finishCardSession() {}
"""

SCENARIOS = r"""
void tap(uint32_t id) {
  memcpy(rfid.uid.uidByte, &id, sizeof(id));
  scanForVisitor();
}
int main() {
  assert(!safeField("  \t ", 16) && !safeField("", 16));
  assert(safeField("Student Name", 24));
  tap(0);
  assert(writes == 0);
  valid = true;
  tap(0);
  assert(writes == 1);
  canSave = true;
  tap(0);  // Retry immediately after the SD failure.
  assert(writes == 2);

  assert(CARD_COOLDOWN_MS == 10000);
  for (unsigned i = 1; i <= 20; ++i) {
    now += 400;  // Cross millis() rollover while other students arrive.
    tap(i);
  }
  assert(writes == 22);
  now += 1000;
  tap(0);
  assert(writes == 22);
  now += 999;
  tap(0);
  assert(writes == 22);
  ++now;
  tap(0);
  assert(writes == 23);

  now += CARD_COOLDOWN_MS;
  for (unsigned i = 0; i < COOLDOWN_SLOTS; ++i) tap(i);
  assert(writes == 23 + COOLDOWN_SLOTS);
  tap(COOLDOWN_SLOTS);
  tap(0);
  assert(writes == 23 + COOLDOWN_SLOTS);
  now += CARD_COOLDOWN_MS;
  tap(COOLDOWN_SLOTS);
  assert(writes == 24 + COOLDOWN_SLOTS);
}
"""
