# partmatch: spec

**User.** Someone at a parts distributor or a small hardware team who receives parts lists with misspelled, partial or descriptive lines and must turn them into parts to buy.

**Core idea.** Look for part numbers in the text first, whole, cut short or with one typing slip. Use the description, package and voltage to choose between parts that share a start. Give every match a probability, and accept it without a human look only above a high bar.

## Acceptance criteria

1. Parts lists from different design tools are read: comma, semicolon or tab, different column titles, and title rows that do not come first.
2. Ordering codes do not matter: `LM358DR` is an `LM358`. A longer number is not a shorter one: `LM3580` is not an `LM358`.
3. One typing slip in a part number still finds the part, with less certainty than the correct spelling.
4. When a number is cut short, package and voltage in the text decide between the variants.
5. A resistor, connector or unknown chip is reported as not in the catalogue and is never accepted.
6. The part number column is never shown to the matcher during the study, and no project owner is on both sides of the split.
7. On projects not used for fitting, the share matched with no human look and its precision are compared with exact lookup and nearest spelling. The bar is chosen without the test projects.

## Out of scope

- Resistors, capacitors, connectors and other parts that KiCad draws as one generic symbol.
- Prices, stock and lifecycle.
- Choosing a replacement part.
