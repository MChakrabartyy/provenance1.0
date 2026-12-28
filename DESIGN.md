# How Unsum looks, and why

Unsum shows its working, so it looks like the thing people already trust to do that: a desk calculator. The page is the
grey-green of its screen, the figures are black, and red means one thing only, which is money owed or lost.

## Choices

| What | Choice | Why |
| --- | --- | --- |
| Screen `#cdd6b4` | Header, first screen, side menu | The calculator's display. It is the brand colour. |
| Ink `#171a12` | Text, buttons, a pressed key | The display's figures. |
| Paper `#fdfdfa`, ground `#eff2e6` | Everything that is read for long | Tinted towards the screen, so the two sit together. |
| Case `#1e2218` | The market section and the footer | The calculator's body. |
| Long `#5b6b2f` | Bars and lines above zero | A darker screen green. |
| Short `#c23321`, red text `#a32616` | Negative amounts and warnings, nothing else | "In the red". Always shown with a minus sign too. |
| Encode Sans | All text | Squared like the lettering on keys, with figures of equal width, so columns line up. |
| Double rule | Under a total | How a finished sum is marked in a ledger. |

## Rules

- A number that can be taken apart is underlined. Pressing it shows the sum, down to the line in the broker's file.
- The start page shows real output of the sample account. `backend/scripts/bake_sample.py` writes it into the site, and a
  test fails if it no longer matches the API.
- Colour is never the only sign. Amounts below zero carry a minus, and a bar's direction says the same as its colour.
- Buttons give a few pixels under the finger and spring back (`frontend/src/press.ts`). Rows that change order travel to
  their new place. With reduced motion switched on, both simply change.
- No customers, reviews or figures are invented. The sample account is, and the page says so.
