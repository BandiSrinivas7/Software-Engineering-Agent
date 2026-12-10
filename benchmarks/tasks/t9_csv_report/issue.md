Add CSV export to format_report
Finance wants to open reports in a spreadsheet. Support `fmt="csv"`: a header row followed by one line per row, lines separated by "\n" with no trailing newline. Values containing commas, quotes or newlines must be quoted per RFC 4180. Keep the existing "text" format and the ValueError for unknown formats.
