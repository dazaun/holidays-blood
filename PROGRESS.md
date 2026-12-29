# Progress

## Works
- Shared core and the countries listed in `src/registry.blood`.
- `compare.py`: AT, DE, GB, US have no difference from the original for 1900 to 2100 (days, both
  languages, observed on and off). AT and DE also for the working days.

## Open
- The other countries, tests, README, BLOOD-NOTES, one full run of `compare.py`.

## Learned about Blood 0.0.26
- A `const` cannot hold function pointers or nested slices: each country has a function `country()`.
- The array length in `const CODES: [str; 4]` must be written out.
- A function's last expression must have the type of its result, so methods that add days return `()`.
- `blood build` wants the entry by its namespace or package: `blood build holidays_compare.main`.
