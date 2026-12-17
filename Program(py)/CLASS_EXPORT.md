# Class attendance

For new student stickers, use the reader's USB registration command, for example

    WRITE|DEMO01|Student 01|CSE|2|STUDENT|A

The recorded section takes priority. Only for missing sections, create or
update LibraryRegisterData/student_sections.csv beside raw_csv_files.
Use one line per student, for example

    usn,section
    TEST-01,A
    TEST-02,B

1. Sync visits. Open Visits and choose Today or a date in History.
2. Click Export class… and select the department, year and section.
3. Enter the start and end in 24-hour time. Check the unique student count.
4. Click Save Excel… and choose the destination. Review the file before sharing it manually.

The export uses all visits for the chosen date, independent
of the search box. Classes are listed when at least one student in the class
visited that day. Students without complete class information are excluded.
If a warning appears, verify the roster and reopen Visits before sharing.

11:00 to 12:00 includes arrivals at 11:00 and excludes arrivals at noon.
Each USN appears once with its first arrival in that window. A student who
entered earlier and stayed through the hour only counts if they entered again
during the window. This report cannot establish how long someone stayed.

To install from the source ZIP, copy the Program(py) folder contents into the
same folders in your source checkout. Run the usual Python GUI. Existing
packaged executables require rebuilding to include these changes.

Use 24:00 as the end time to include the final minute of the day. The app
rechecks the visit file and current section assignments before saving.
If they changed, cancel the form and check the refreshed list before exporting.
Resolve conflicting classes for the same USN in the selected time range first.
