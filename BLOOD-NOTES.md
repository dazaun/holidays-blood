# Notes on Blood 0.0.26

What the port met in the language, each with the smallest example and what the code does instead. All
examples were checked with `blood check` of version 0.0.26. None of them blocked the work, and no wrong
result of the compiler or of `std` was found.

## A `const` cannot hold a function

```blood
priv fn one() -> u8 { 1 }
pub struct Entry { pub code: str, pub run: fn() -> u8 }
pub const ENTRIES: [Entry; 1] = [Entry { code: "A", run: one }]
```

`rejected invalid_const_expression`. A function pointer needs no allocation, so a constant table of rules
would be natural here.

Instead: each country has a function `country()` that builds its description, and `find_country` in
`src/registry.blood` is a `match`. A new country therefore needs two lines there, one in `CODES` and one in
`find_country`.

## A `const` cannot hold a slice inside a struct

```blood
pub struct Place { pub code: str, pub aliases: [str] }
pub const PLACES: [Place; 1] = [Place { code: "A", aliases: ["B", "C"] }]
```

`rejected view_escapes`. The same happens with `pub const CODES: [str] = ["A", "B"]`.

Instead: the subdivisions and their aliases are `Vec`s, built each time a calendar is made.

## The length of a constant array must be written out

```blood
pub const CODES: [str; _] = ["A", "B"]
```

`rejected syntax_error: expected a written-out number as the array's length`. Whoever adds a country also
changes the `36` in `CODES`. The compiler reports a wrong number, so this is only a small extra step.

## A list in a `for` header does not get its type from the loop's body

```blood
priv fn next(year: i32) -> i32 { year + 1 }
pub fn last() -> i32 {
    let found = 0i32
    for year in [2024, 2025] { found = next(year) }
    found
}
```

`rejected untyped_literal`. The message names the solution: `[2024i32, 2025]`.
