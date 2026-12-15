# Contributing

Thanks for helping make ShelfLint catch more real catalog problems.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

No dependencies are needed; ShelfLint is standard-library only, and it
should stay that way unless there is a very good reason.

## Good contributions

- A new check, with a test and a row in `examples/products.csv` that triggers it
- A risky-claim pattern for a category you sell in (pet, electronics,
  cosmetics, baby, supplements...) — in any language
- A header alias from a real Shopify / WooCommerce / supplier export
- Documentation fixes, especially in the Chinese README

## Ground rules

- ShelfLint flags problems; it does not rewrite product facts. A check may
  say "this claim needs evidence", never "replace it with this claim".
- No network calls in the default path. Anything that fetches a URL must be
  opt-in behind a flag.
- Keep messages plain: what is wrong, and what to do about it.
