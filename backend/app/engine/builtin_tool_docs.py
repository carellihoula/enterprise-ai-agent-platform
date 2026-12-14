"""Human documentation of the native builtin tools.

The `description` of each tool in `builtin_tools.py` is written for the model, which reads it
to decide when to call the tool. This module holds the documentation written for people
instead: a one-line summary for the catalog and a guide for each tool's detail page. Keeping
them apart lets the docs change without changing how agents pick their tools.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BuiltinToolDoc:
    """Documentation of one builtin tool for the catalog and its detail page.

    Attributes:
        summary (str): One line shown on the catalog card.
        overview (str): What the tool does, in a short paragraph.
        use_cases (list[str]): Situations where an agent should call it.
        example_prompts (list[str]): User requests that typically make an agent call it.
        limits (list[str]): Limits, timeouts and safety rules it enforces.
        requirements (list[str]): What must be configured before it works.
    """

    summary: str
    overview: str
    use_cases: list[str] = field(default_factory=list)
    example_prompts: list[str] = field(default_factory=list)
    limits: list[str] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)


BUILTIN_TOOL_DOCS: dict[str, BuiltinToolDoc] = {
    "get_current_datetime": BuiltinToolDoc(
        summary="Gives the agent today's date and time in any timezone.",
        overview=(
            "Models do not know the current date: they only know when their training data "
            "stops. This tool returns the real date, time, weekday and Unix timestamp in the "
            "timezone the agent asks for."
        ),
        use_cases=[
            'Answering questions about today, deadlines or durations ("how many days until…").',
            "Dating a report or a summary.",
            "Converting a time between timezones.",
        ],
        example_prompts=[
            "What is today's date?",
            "What time is it in New York right now?",
            "How many days are left before the end of the quarter?",
        ],
        limits=[
            "Timezones use IANA names (Europe/Paris, America/New_York); others are rejected.",
            "Defaults to UTC when no timezone is given.",
        ],
    ),
    "calculator": BuiltinToolDoc(
        summary="Computes exact results instead of letting the model guess.",
        overview=(
            "Models often make arithmetic mistakes. The calculator evaluates an expression "
            "exactly: the four operations, powers (^ or **), percentages (18.5% * 2340000), "
            "modulo (10 % 3) and functions such as sqrt, round, log, sin or abs."
        ),
        use_cases=[
            "Percentages, growth rates, margins and CAGR.",
            "Unit conversions and multi-step financial calculations.",
            "Any figure the answer must get exactly right.",
        ],
        example_prompts=[
            "Compute 18.5% of 2,340,000 €.",
            "Revenue went from 1.2M€ to 1.5M€ in 3 years. What is the CAGR?",
        ],
        limits=[
            "Only arithmetic: no variables, loops or other Python code.",
            "Numbers use '.' for decimals and no thousands separators (2340000.5).",
            "Results too large to represent, and divisions by zero, return an error.",
            "Runs on a whitelist of operations, so it can never execute arbitrary code.",
        ],
    ),
    "fetch_webpage": BuiltinToolDoc(
        summary="Reads the text of a public web page.",
        overview=(
            "Downloads a public page and returns its title and readable text, without scripts, "
            "styles or markup. Agents usually call it after web_search, to read the full "
            "article behind a search result."
        ),
        use_cases=[
            "Reading an article, a documentation page or a press release.",
            "Checking what a page actually says before quoting it.",
        ],
        example_prompts=[
            "Summarize this article: https://example.com/news/…",
            "What does this documentation page say about rate limits?",
        ],
        limits=[
            "Only http:// and https:// addresses.",
            "Blocks localhost and private network addresses, so an agent cannot reach "
            "internal services.",
            "Follows up to 5 redirects, checking each new address against the same rules.",
            "Gives up after 10 seconds, and reads at most 3 MB of the page.",
            "Returns 8,000 characters by default, 50,000 at most (max_chars).",
            "Only web pages and text: PDFs, images and other files are refused.",
            "Pages that need JavaScript or a login return little or no text.",
        ],
    ),
    "parse_csv_excel": BuiltinToolDoc(
        summary="Turns CSV or Excel content into headers and rows.",
        overview=(
            "Reads CSV text, or a CSV or XLSX file attached to the conversation, and returns its "
            "column headers and rows as structured data the agent can reason about. It detects "
            "the CSV separator (comma, semicolon, tab) and reads any sheet of a workbook by name."
        ),
        use_cases=[
            "Reading a small table pasted in the conversation.",
            "Looking at the first rows of a file before analyzing it.",
        ],
        example_prompts=[
            "Here is a CSV export of our leads: which ones are still pending?",
        ],
        limits=[
            "Returns the first 100 rows by default, 1,000 at most (max_rows).",
            "Reads only files attached to the conversation by the user, never server files.",
            "Values are raw: dates come as Excel serial numbers. Old .xls files are not supported.",
            "For calculations over a whole file, analyze_spreadsheet is a better fit.",
        ],
    ),
    "analyze_spreadsheet": BuiltinToolDoc(
        summary="Runs Pandas analysis on an uploaded spreadsheet in a sandbox.",
        overview=(
            "The agent writes Python/Pandas code that runs against a CSV or XLSX file the user "
            "attached to the conversation. The file is preloaded as `df`; the code assigns "
            "`result` or prints what it wants to return."
        ),
        use_cases=[
            "Totals, averages, group-bys and pivots over a whole file.",
            "Finding outliers, duplicates or missing values.",
            "Comparing several sheets of the same workbook.",
        ],
        example_prompts=[
            "Which region had the highest revenue in this file?",
            "Give me the monthly total of the attached sales export.",
        ],
        limits=[
            "Works only on a file attached to the conversation, by the same user and workspace.",
            "Runs in an isolated process that stops after 15 seconds.",
            "Output is cut at 12,000 characters.",
        ],
    ),
    "extract_pdf_text": BuiltinToolDoc(
        summary="Extracts the text of a PDF document.",
        overview=(
            "Reads a PDF attached to the conversation and returns its text, page by page, so the "
            "agent can summarize it, answer questions about it or quote it."
        ),
        use_cases=[
            "Summarizing a contract, a report or an invoice.",
            "Finding a clause or a figure in a long document.",
        ],
        example_prompts=[
            "Summarize the attached contract.",
            "What is the total amount on this invoice?",
        ],
        limits=[
            "Reads the first 20 pages by default, 100 at most (max_pages).",
            "Reads only files attached to the conversation by the user, never server files.",
            "Scanned PDFs (images without a text layer) return no text: there is no OCR.",
        ],
    ),
    "json_query": BuiltinToolDoc(
        summary="Picks values out of JSON data with a path expression.",
        overview=(
            "Extracts nested values from JSON data with a path such as `$.users[*].email`. "
            "It helps the agent work on large API responses without copying them in full."
        ),
        use_cases=[
            "Extracting one field from every item of a list.",
            "Reading a deeply nested value from an API response.",
        ],
        example_prompts=[
            "From this JSON, list the email of every admin user.",
        ],
        limits=[
            "Supports dots, indexes ([0], [-1]) and wildcards ([*]); not filters or functions.",
            "A path that matches nothing returns null.",
        ],
    ),
    "web_search": BuiltinToolDoc(
        summary="Searches the live web for current information and sources.",
        overview=(
            "Searches the web through Tavily and returns an answer summary with the best "
            "results and their URLs. The agent picks a quick or an in-depth search, and can "
            "limit it to news."
        ),
        use_cases=[
            "Questions about recent events, prices or releases.",
            "Market research and competitor analysis that needs sources.",
            "Checking a fact the model may not know.",
        ],
        example_prompts=[
            "What are the latest announcements about the Model Context Protocol?",
            "Who are the main competitors of our product in Europe?",
        ],
        limits=[
            "Returns 1 to 10 results (5 by default).",
            "Gives up after 15 seconds.",
            "Each search counts against your Tavily plan.",
        ],
        requirements=[
            "A Tavily API key in the backend environment (TAVILY_API_KEY).",
        ],
    ),
}
