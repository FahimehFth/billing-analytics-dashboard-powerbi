/*
================================================================================
  Billing Analytics Dashboard — Power Query (M) transformations
================================================================================
  These are four separate queries. In Power BI Desktop:
    Home > Transform data  (opens Power Query Editor)
    For each block below: New Source > Blank Query > Advanced Editor,
    paste the block, and rename the query to the name shown in the header.

  Query order / dependencies:
    1. fnParseDate   – helper function (no dependencies)
    2. Customers     – cleaned dimension  (uses fnParseDate)
    3. Invoices      – cleaned fact        (uses fnParseDate + Customers)
    4. (Calendar is built in DAX / see data-model.md — not here)

  Adjust the file path in the Csv.Document / File.Contents step to wherever
  you saved the CSVs (…/billing-analytics-dashboard/data/…).
================================================================================
*/


// =============================================================================
// QUERY 1 — fnParseDate   (custom function)
// -----------------------------------------------------------------------------
// The source CSVs contain dates in several formats:
//   yyyy-MM-dd (ISO), MM/dd/yyyy, dd-MMM-yyyy, and "MMM dd, yyyy".
// This function tries each known format in turn and returns a proper date,
// or null if the text is blank / unparseable. Using an invariant culture
// keeps parsing deterministic regardless of the machine's regional settings.
// =============================================================================
let
    fnParseDate = (input as nullable text) as nullable date =>
        let
            txt = if input = null then "" else Text.Trim(input),
            result =
                if txt = "" then
                    null
                else
                    // Try each format; the first that succeeds wins.
                    let
                        tryFormats = {
                            [F = "yyyy-MM-dd"],
                            [F = "MM/dd/yyyy"],
                            [F = "dd-MMM-yyyy"],
                            [F = "MMM dd, yyyy"]
                        },
                        attempts = List.Transform(
                            tryFormats,
                            each try Date.FromText(txt, [Format = _[F], Culture = "en-US"]) otherwise null
                        ),
                        firstOk = List.First(List.Select(attempts, each _ <> null), null)
                    in
                        firstOk
        in
            result
in
    fnParseDate


// =============================================================================
// QUERY 2 — Customers   (cleaned dimension table)
// -----------------------------------------------------------------------------
//  - Standardizes customer_name casing (Proper Case) and trims whitespace
//  - Replaces missing region with "Unknown" so slicers don't drop blanks
//  - Sets correct data types
// =============================================================================
let
    Source = Csv.Document(
        File.Contents("C:\Users\fahim\PycharmProjects\billing-analytics-dashboard\data\customers.csv"),
        [Delimiter = ",", Columns = 5, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),

    // Standardize customer_name: trim, collapse, and apply proper casing.
    TrimmedName = Table.TransformColumns(Promoted, {{"customer_name", Text.Trim, type text}}),
    CleanCase   = Table.TransformColumns(TrimmedName, {{"customer_name", Text.Proper, type text}}),

    // Replace missing / blank regions with a usable label.
    FilledRegion = Table.ReplaceValue(
        CleanCase, "", "Unknown", Replacer.ReplaceValue, {"region"}
    ),
    FilledRegion2 = Table.ReplaceValue(
        FilledRegion, null, "Unknown", Replacer.ReplaceValue, {"region"}
    ),

    // Parse signup_date and set types.
    ParsedSignup = Table.TransformColumns(FilledRegion2, {{"signup_date", fnParseDate, type date}}),
    Typed = Table.TransformColumnTypes(
        ParsedSignup,
        {
            {"customer_id", type text},
            {"customer_name", type text},
            {"segment", type text},
            {"region", type text}
        }
    )
in
    Typed


// =============================================================================
// QUERY 3 — Invoices   (cleaned fact table)
// -----------------------------------------------------------------------------
//  - Fixes mixed date formats (invoice_date, due_date, paid_date)
//  - Removes ~30 fully-duplicated rows
//  - Sets data types (amount = decimal)
//  - Adds "Days Overdue" (days past due, as of today for unpaid; days-late for paid)
//  - Merges with Customers to validate the key and (optionally) enrich
//
//  NOTE ON THE MERGE: In the star schema the fact relates to the Customers
//  dimension on customer_id, so region/segment do NOT need to live on the fact.
//  The merge below is kept for referential-integrity validation (any null
//  segment after expand = an orphan invoice with no matching customer). Expand
//  extra columns only if you specifically want a flattened table.
// =============================================================================
let
    Source = Csv.Document(
        File.Contents("C:\Users\fahim\PycharmProjects\billing-analytics-dashboard\data\invoices.csv"),
        [Delimiter = ",", Columns = 7, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),

    // Remove fully-duplicated rows (the ~30 injected duplicates).
    Deduped = Table.Distinct(Promoted),

    // Parse the three date columns with the flexible parser.
    ParsedDates = Table.TransformColumns(
        Deduped,
        {
            {"invoice_date", fnParseDate, type date},
            {"due_date", fnParseDate, type date},
            {"paid_date", fnParseDate, type date}
        }
    ),

    // Set remaining types.
    Typed = Table.TransformColumnTypes(
        ParsedDates,
        {
            {"invoice_id", type text},
            {"customer_id", type text},
            {"amount", type number},
            {"status", type text}
        }
    ),

    // Add Days Overdue.
    //   Paid   -> days paid late  = max(0, paid_date - due_date)
    //   Unpaid -> days past due   = max(0, today     - due_date)
    Today = Date.From(DateTime.LocalNow()),
    WithDaysOverdue = Table.AddColumn(
        Typed,
        "Days Overdue",
        each
            let
                due = [due_date],
                endRef = if [paid_date] <> null then [paid_date] else Today,
                diff = if due = null then null else Duration.Days(endRef - due)
            in
                if diff = null then null else List.Max({0, diff}),
        Int64.Type
    ),

    // Merge with Customers for key validation (see note above).
    Merged = Table.NestedJoin(
        WithDaysOverdue, {"customer_id"},
        Customers, {"customer_id"},
        "CustomerMatch", JoinKind.LeftOuter
    ),
    // Expand segment purely to validate the key; drop this step for a lean fact.
    Validated = Table.ExpandTableColumn(Merged, "CustomerMatch", {"segment"}, {"_segment_check"}),
    RemoveValidation = Table.RemoveColumns(Validated, {"_segment_check"})
in
    RemoveValidation
