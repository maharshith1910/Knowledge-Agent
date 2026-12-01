# NorthStar Rev SQL Style Guide

## Purpose
Clean, predictable SQL prevents silent calculation errors in Gross-to-Net analytics
and makes LookML derived tables, SQLite diagnostic queries, and PS troubleshooting
snippets straightforward to peer-review. All SQL scripts, database migrations, and
agent-generated read-only queries must follow these standards.

## Formatting and Naming Conventions
- Use `UPPERCASE` for SQL keywords (`SELECT`, `FROM`, `WHERE`, `JOIN`, `GROUP BY`,
  `HAVING`, `ORDER BY`) and `snake_case` for all table names, column names, and CTE
  aliases.
- Prefer **Common Table Expressions (CTEs)** over deeply nested subqueries so each
  transformation stage has a clear business name (for example, `active_customers`,
  `open_sev1_tickets`, `cognos_duplicates`).
- List explicit column names in `SELECT` statements; reserve `SELECT *` strictly for
  quick interactive inspection paired with a small `LIMIT`.
- Always write explicit join keywords (`INNER JOIN`, `LEFT JOIN`) rather than comma
  joins in the `FROM` clause, and qualify every column with a short, meaningful table
  alias whenever two or more tables are joined.

## Data Types, Dates, and Financial Precision
- Store monetary values as integer minor units (cents) or `NUMERIC(14, 2)`—never
  binary floating-point `REAL` or `FLOAT` in production financial ledgers.
- Store all timestamps in **UTC ISO-8601 format** (`YYYY-MM-DDTHH:MM:SSZ`) and
  calendar dates as `YYYY-MM-DD` so lexicographical sorting matches chronological order.
- Guard every ratio or percentage calculation against division by zero using
  `NULLIF(denominator, 0)` and document rounding rules (half-up to 2 decimal places).

## Read-Only Diagnostic Query Guardrails
PS engineers and automated RAG tools querying the operational SQLite database or
warehouse replicas must obey strict read-only safety rules:
- Permit only single-statement `SELECT` or `WITH ... SELECT` queries.
- Prohibit `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `ATTACH`,
  `DETACH`, and state-changing `PRAGMA` statements.
- Apply a default `LIMIT 100` on unbounded row listings so large ticket or invoice
  tables never overwhelm agent context windows or UI memory.
- Never interpolate unescaped user strings directly into SQL; use parameterized
  queries or strict allow-listed query validators in application code.
