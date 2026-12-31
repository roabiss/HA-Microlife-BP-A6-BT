# Changelog

## 1.1.1

- New icon with a transparent background (no white tile)
- README banner with the new icon
- No change to how the integration works

## 1.1.0

Restart Home Assistant after updating, then reload the browser page.

- New option under Configure → “Who can move measurements”: when on, only administrators can move measurements between persons (card, selector and action); off by default
- README: states that every Home Assistant user can see all stored measurements, and by default move them
- README: installation by searching in the Marketplace or HACS, now that the integration is in the default list

## 1.0.1

Corrections after a review of 1.0.0. Restart Home Assistant after updating, then reload the browser page.

- Deleting a person now makes their measurements unassigned and removes their statistics; changing only the capitals of a name keeps the measurements
- Names that clash with each other or are reserved are refused with a message
- A measurement dated in the future raises a repair notice asking to set the monitor's clock
- An error while disconnecting no longer discards a successful read
- Card: subscribes again by itself after Home Assistant restarts
- Card: the selection is cleared when the period changes; readable text on the “Elevated” badge
- Removed a device-info usage that Home Assistant 2026.12 reports as deprecated
- Missing translation added; distinct icons for “Elevated” and “Hypotension”
- Checks: HACS validation and a weekly run

## 1.0.0

First regular release. The integration is the same as in 0.3.1.

- Automatic reading of the Microlife BP A6 BT over Bluetooth, with history import
- Several persons, optionally linked to Home Assistant persons
- Evaluation, long-term statistics, event and actions
- Dashboard card with the last measurement, table and charts

## 0.3.1

Restart Home Assistant after updating, then reload the browser page.

- Card: box with the last measurement of the chosen person, with the evaluation in colour
- Card: “Whose is it?” buttons assign an unassigned last measurement with one tap
- Card: evaluation column in the table

## 0.3.0

Restart Home Assistant after updating, then reload the browser page.

- New dashboard card “Microlife BP”: person and period selectors, table of readings with values over the thresholds in red, blood pressure chart with threshold lines, pulse chart
- Readings can be moved to another person from the card's table
- Pre-releases are published only after the checks pass

## 0.2.2

- README: banner, badges, summary, credits and disclaimer
- No change to the integration itself

## 0.2.1

- Integration icon
- Name changed to “Microlife BP A6 BT” (the domain and the entities are unchanged)

## 0.2.0

- Evaluation sensor for the monitor and for each person
- Names can be linked to Home Assistant persons
- Moving stored measurements to another person, from Configure and through actions
- The monitor is told the session is over after each read
- “Set clock” button (experimental)

## 0.1.0

- First version: automatic reading, history import, several persons
