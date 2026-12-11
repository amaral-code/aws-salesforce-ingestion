# Salesforce → S3 ingestion with Lambda · NovaTech

[![CI](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml) [![Release](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml)

[Português](README.md)

**A daily copy of Salesforce into the AWS data lake that does not lose records silently.** A Lambda reads changed opportunities and leads, deleted ones included, and writes day-partitioned Parquet to S3, with least-privilege IAM, error and silence alarms and a budget. Synthetic data; NovaTech is fictional. **Live on AWS since 2026-12-03** (us-east-2); tests use a simulated AWS (moto).

## Explain it in 1 minute

1. **Problem:** "copy what changed since last time" silently loses records: deletions vanish, system-made changes do not show, long transactions arrive after the cut-off.
2. **Decision:** a Python Lambda rather than AppFlow, Fivetran or Glue, because the volume is small and every window rule must be testable. `SystemModstamp` windows with lag and overlap, `queryAll` for deletions, **data before watermark**, and an `If-Match` watermark.
3. **Engineering:** CloudFormation with 9 services, an enforced least-privilege policy, 45 tests without an AWS account, package tested on the official Lambda image.
4. **Proof:** 10 of 10 scenarios vs 4 of 10 for the naive load; on AWS, 8,278 rows equal to the org, 37 deletions included, in 4.3 s; measured capacity of 1 million rows at 227 MB.
5. **What went wrong:** the first scheduled run failed because the secret was empty, and the alarm fired as designed. And the log, built not to leak data, only wrote `ClientError`: a watermark conflict, a denied permission and a missing bucket looked identical to whoever was on call. It now logs the AWS error code, never the message.

**Capacity** ([`resultados/capacidade.csv`](resultados/capacidade.csv)): peak memory grows from 99 MB to 227 MB at 1 million rows; conversion and Parquet run at about 8,400 rows/s, while the whole run on AWS did about 1,900/s, so Salesforce is roughly 80% of the time and caps a 10-minute run at about 1.1 million rows (an estimate from an 8k-row load).

## Limits

the daily runs since 2026-12-03 were not checked in this review (the AWS CLI session had expired, and signing in is the owner's call); the log fix is in git, not yet deployed; the Salesforce app runs as an admin, not a read-only integration user; transactions over 35 minutes would still be lost; the bronze layer repeats rows by design; new fields must be added to the list.

Decisions with rejected alternatives: [`docs/decisoes.md`](docs/decisoes.md). Runbook: [`docs/runbook.md`](docs/runbook.md) (both in Portuguese).

## License

MIT
