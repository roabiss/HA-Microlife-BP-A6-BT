<p align="center"><img src="assets/banner.png" alt="Microlife BP A6 BT for Home Assistant"></p>

# Microlife BP A6 BT for Home Assistant

[![Release](https://img.shields.io/github/v/release/roabiss/HA-Microlife-BP-A6-BT?style=for-the-badge)](https://github.com/roabiss/HA-Microlife-BP-A6-BT/releases)
[![License](https://img.shields.io/github/license/roabiss/HA-Microlife-BP-A6-BT?style=for-the-badge)](LICENSE)
[![HACS](https://img.shields.io/badge/HACS-Default-41BDF5?style=for-the-badge)](https://hacs.xyz)
[![Checks](https://img.shields.io/github/actions/workflow/status/roabiss/HA-Microlife-BP-A6-BT/validate.yml?branch=main&style=for-the-badge&label=checks)](https://github.com/roabiss/HA-Microlife-BP-A6-BT/actions/workflows/validate.yml)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.10.4%2B-18BCF2?style=for-the-badge)](https://www.home-assistant.io)

*Unofficial integration. Not affiliated with Microlife. Not a medical product. [Română mai jos](#microlife-bp-a6-bt-pentru-home-assistant).*

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=roabiss&repository=HA-Microlife-BP-A6-BT&category=integration)
[![Add the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=microlife_bp)

**What you get**

- The Microlife BP A6 BT blood pressure monitor in Home Assistant over Bluetooth, through the adapters and ESPHome proxies you already have
- No cloud, no phone app, no code on the ESP, no YAML
- Automatic reading: take a measurement and it is in Home Assistant a few seconds later
- Systolic, diastolic, pulse and an evaluation (normal, elevated, hypertension…) of every measurement
- History import: everything in the monitor's memory, at the hour it was really taken
- Several people on one monitor, each with their own sensors and statistics, optionally linked to Home Assistant persons
- Moving a measurement to another person, from the interface
- A dashboard card with the table of readings and blood pressure and pulse charts
- An event and actions for your own automations
- English and Romanian

Custom integration for the **Microlife BP A6 BT** blood pressure monitor. It reads the
monitor over Bluetooth, locally, through any Bluetooth adapter or ESPHome Bluetooth proxy
that Home Assistant uses.

> **Status:** tested on a real BP A6 BT, with ESPHome Bluetooth proxies and Home
> Assistant 2026.12. Other Microlife models are not supported. Not a medical product;
> do not base treatment decisions on it.

## What it does

- Home Assistant discovers the monitor by itself the first time a scanner hears it.
- The monitor switches Bluetooth on after a measurement. As soon as any scanner hears
  it, the integration connects, reads the whole memory and disconnects.
- Sensors for systolic, diastolic and pulse of the newest measurement, the time it was
  taken, the number of measurements in the monitor's memory and the time of the last read.
- **History import**: every measurement in the monitor's memory, including those taken
  before the integration was installed, is written to Home Assistant's long-term
  statistics at the hour it was really taken.
- **Several people, one monitor**: the BP A6 BT has a single memory and does not know
  who took a measurement. You can name the people who use it; each gets their own
  sensors and statistics.
- An **evaluation** sensor (normal, elevated, hypertension stage 1 and 2, hypertensive
  crisis, hypotension) for the monitor and for each person.
- An event, `microlife_bp_measurement`, for every new measurement.
- Actions to read the stored measurements and to move them between persons.

## Requirements

- Home Assistant 2026.10.4 or newer.
- A Bluetooth adapter or ESPHome Bluetooth proxy **that allows connections**
  (`bluetooth_proxy: active: true`) within range of the monitor.
- Nothing else may connect to the monitor: close the Microlife phone app and remove any
  ESPHome `ble_client` configured for it. The monitor accepts one connection at a time.

## Installation (Marketplace or HACS)

On Home Assistant 2026.11 and newer the Marketplace is built in (Settings →
Marketplace); on older versions use HACS, with the *Open this repository in HACS*
button above or by hand:

1. Settings → Marketplace (or HACS): search for **Microlife BP A6 BT**.
2. Install it and restart Home Assistant.

The integration is in the default HACS list. If the search does not find it yet, add
`https://github.com/roabiss/HA-Microlife-BP-A6-BT` under **Custom repositories**, type
**Integration**.

## Setup

1. Take a measurement so the monitor switches Bluetooth on.
2. Settings → Devices & services: the monitor appears as discovered. Choose **Add**.
   (Or **Add integration** → *Microlife BP A6 BT* while the monitor is awake.)
3. Optionally enter the names of the people who use the monitor.

The first read imports everything in the monitor's memory as history. Those
measurements belong to nobody, because it is no longer known who took them.

## Several people

With names configured you get two selectors on the monitor's device:

- **Current person**: set it before measuring; new measurements go to that person.
- **Person of last measurement**: if the wrong person was selected, change it here and
  the newest measurement moves to the right person, statistics included.

Names can be changed later under **Configure** → *People using the monitor*. If Home
Assistant has persons defined, each name can be linked to one; the link is added to the
event (`person_entity_id`) and to the person's sensors.

Deleting a name removes that person's sensors and statistics, and their measurements
become unassigned; move them to someone else first if you want to keep them assigned.
If a measurement arrives dated in the future, Home Assistant shows a repair notice:
the monitor's clock is wrong (see *Setting the clock*).

### Who can see and move measurements

Every Home Assistant user, administrator or not, can see the stored measurements of
every person and, by default, move them from one person to another (from the card, the
selector and the action). That is usually what a household wants, but blood pressure is
sensitive information: do not give a Home Assistant account to someone who should not
see it.

To stop other users from moving measurements, an administrator can turn on
**Configure** → *Who can move measurements* → *Only administrators can move
measurements*. Everyone can still see the measurements and choose the current person;
automations and scripts are not affected. Seeing the measurements cannot be restricted
per user.

### Correcting older measurements

**Configure** → *Move measurements to another person* lists the stored measurements,
newest first. Choose one or more and the person they belong to.

The same is available as actions, for scripts and automations:

- `microlife_bp.get_measurements` returns the stored measurements (optionally of one
  person, within a period).
- `microlife_bp.assign_measurement` moves the measurement taken at a given date and
  time to a person.

## Evaluation

| Category | Condition (checked top to bottom) |
| --- | --- |
| Hypertensive crisis | systolic ≥ 180 or diastolic ≥ 120 |
| Hypertension stage 2 | systolic ≥ 140 or diastolic ≥ 90 |
| Hypertension stage 1 | systolic ≥ 130 or diastolic ≥ 80 |
| Elevated | systolic ≥ 120 |
| Hypotension | systolic < 90 or diastolic < 60 |
| Normal | everything else |

This is a simple classification of single readings, not a diagnosis.

## Setting the clock

The **Set clock** button sends Home Assistant's local time to the monitor. The command
comes from the protocol of a sibling model and was confirmed on one BP A6 BT: press it
with the monitor awake and check the time on its display afterwards.

## Dashboard card

<p align="center"><img src="assets/card.png" width="820" alt="The card: table of readings and charts (example data)"></p>

The integration brings its own card, **Microlife BP**: add it from the card picker of
any dashboard (search for “Microlife”). Nothing has to be installed or added to the
dashboard resources. After installing or updating the integration, reload the browser
page once so the card is loaded.

- Choose the person and the period (7, 30, 90 days, 1 year, all) at the top.
- The box at the top shows the last measurement of the chosen person, with its
  evaluation in colour. While that measurement belongs to nobody, buttons with the
  persons' names let you assign it with one tap.
- The table lists the stored readings, newest first; values at or above the thresholds
  are red, and the last column shows the evaluation as a coloured dot.
- The blood pressure chart shows systolic and diastolic with the thresholds as dotted
  lines; the pulse chart is below. On a phone the charts come first, then the table.
- With persons configured, tap one or more rows and choose **Move to** to give those
  readings to another person.

The card uses the exact readings stored by the integration, not the hourly statistics.
In its settings you can choose the monitor, a title, the thresholds (135/85 mmHg by
default, the usual limits for measurements taken at home), the period shown first and
whether the table and the charts are shown. The thresholds only affect the card; the
evaluation sensor keeps its own categories.

## Graphs of the history

The imported history lives in long-term statistics, not in the sensors' state history
(Home Assistant cannot write states into the past). To see it, add a
**Statistics graph** card and pick the series named after the monitor, for example
*Microlife BP A6 BT Systolic* or *Microlife BP A6 BT Ana Systolic*.

Statistics are hourly. Several measurements within the same hour appear as the mean,
minimum and maximum of that hour. The exact time of each measurement is in the
`recent` attribute of the *Last measurement* sensor and in the event.

## Event

`microlife_bp_measurement` is fired once per new measurement (not for the history
imported at the first read):

```yaml
device_id: <id of the monitor>
address: "18:7A:93:xx:xx:xx"
systolic: 122
diastolic: 77
pulse: 92
measured_at: "2026-12-05T11:27:00+02:00"
person: Ana                     # or null
person_entity_id: person.ana    # or null
```

## Good to know

- The monitor's clock has no time zone. Times are taken to be in Home Assistant's
  time zone, so keep the monitor's clock set correctly.
- The monitor keeps 99 measurements and then overwrites the oldest. The integration
  keeps its own copy, so nothing already read is lost.
- While the monitor keeps advertising after a measurement it is read again at most
  every 90 seconds.
- **Read now** only works while the monitor is awake (Bluetooth symbol on its display).
- After reading, the integration tells the monitor the session is over, so it does not
  stay connected. If the monitor does not accept that command, nothing is lost.
- Removing the integration deletes its stored measurements; the statistics stay.

## Protocol

Service `FFF0`, write to `FFF2`, notifications on `FFF1`. Frames are
`4D xx LH LL …` where `LH LL` is the big-endian length of what follows and the last
byte is the sum of all preceding bytes modulo 256.

Read command: `4D FF 00 09 00 00 00 00 00 00 00 FD 52`.

In the answer, byte 7 is the number of measurements and 7-byte records start at
byte 33, oldest first:

```
[systolic][diastolic][pulse][b3][b4][minute][b6]
day   = b3 & 0x1F
hour  = b4 & 0x1F
month = ((b4 >> 6) << 2) | (b3 >> 6)
year  = 2000 + (b6 & 0x7F)        bit 7 of b6: flag, meaning unknown
```

Other Microlife models use the same framing with a different record layout (see
[joergmlpts/blood-pressure-monitor](https://github.com/joergmlpts/blood-pressure-monitor)
for the BP3GY1-2N). Only the BP A6 BT is supported here.

## Development

```
pip install -r requirements_test.txt
pytest
```

The test frames are generated; the repository contains no real measurements.

## Credits, license, disclaimer

- The frame format and the commands for ending a session and setting the clock were
  documented, for a sibling model, by
  [joergmlpts/blood-pressure-monitor](https://github.com/joergmlpts/blood-pressure-monitor)
  (MIT). The record layout of the BP A6 BT was worked out from recordings of a real
  monitor; the code here is an independent implementation.
- The code was written with the help of an AI coding assistant (Claude) and
  tested by the author on a real BP A6 BT with ESPHome Bluetooth proxies.
- License: [MIT](LICENSE). Provided as is, without warranty.
- Microlife is a trademark of its owner. This project is independent and unofficial.
- Not a medical product. The values are those stored by the monitor; the evaluation is
  a simple classification of single readings, not a diagnosis.

---

# Microlife BP A6 BT pentru Home Assistant

*Integrare neoficială. Fără legătură cu Microlife. Nu este un produs medical.*

**Ce primești**

- Tensiometrul Microlife BP A6 BT în Home Assistant prin Bluetooth, prin adaptoarele și proxy-urile ESPHome pe care le ai deja
- Fără cloud, fără aplicația de telefon, fără cod pe ESP, fără YAML
- Citire automată: faci o măsurătoare și apare în Home Assistant după câteva secunde
- Sistolică, diastolică, puls și evaluarea (normal, tensiune crescută, hipertensiune…) fiecărei măsurători
- Import de istoric: tot ce e în memoria aparatului, la ora reală a măsurătorii
- Mai multe persoane pe același aparat, fiecare cu senzori și statistici proprii, opțional legate de persoanele din Home Assistant
- Mutarea unei măsurători la altă persoană, din interfață
- Card de dashboard cu tabelul măsurătorilor și grafice de tensiune și puls
- Eveniment și acțiuni pentru automatizările tale
- Română și engleză

Integrare pentru tensiometrul **Microlife BP A6 BT**. Îl citește prin Bluetooth, local,
prin orice adaptor sau proxy Bluetooth ESPHome folosit de Home Assistant.

> **Stadiu:** testată pe un BP A6 BT real, cu proxy-uri Bluetooth ESPHome și Home
> Assistant 2026.12. Alte modele Microlife nu sunt suportate. Nu este un produs medical;
> nu lua decizii de tratament pe baza ei.

## Ce face

- Home Assistant descoperă singur tensiometrul prima dată când îl aude un scaner.
- După o măsurătoare, tensiometrul pornește Bluetooth-ul. Când îl aude un scaner,
  integrarea se conectează, citește toată memoria și se deconectează.
- Senzori pentru sistolică, diastolică și puls, ora ultimei măsurători, numărul de
  măsurători din memoria aparatului și ora ultimei citiri.
- **Import de istoric**: toate măsurătorile din memoria aparatului, inclusiv cele de
  dinaintea instalării, ajung în statisticile Home Assistant, la ora lor reală.
- **Mai multe persoane**: aparatul are o singură memorie și nu știe cine a măsurat.
  Poți introduce numele persoanelor; fiecare primește senzori și statistici proprii.
- Un senzor de **evaluare** (normal, tensiune crescută, hipertensiune stadiul 1 și 2,
  criză hipertensivă, hipotensiune), pentru aparat și pentru fiecare persoană.
- Un eveniment, `microlife_bp_measurement`, la fiecare măsurătoare nouă.
- Acțiuni pentru citirea măsurătorilor salvate și mutarea lor între persoane.

## Cerințe

- Home Assistant 2026.10.4 sau mai nou.
- Un adaptor sau proxy Bluetooth ESPHome **care permite conexiuni**
  (`bluetooth_proxy: active: true`), în raza tensiometrului.
- Nimic altceva nu trebuie să se conecteze la tensiometru: închide aplicația Microlife
  de pe telefon și scoate orice `ble_client` ESPHome configurat pentru el.

## Instalare (Marketplace sau HACS)

De la Home Assistant 2026.11, Marketplace este inclus (Setări → Marketplace); pe
versiuni mai vechi se folosește HACS.

1. Setări → Marketplace (sau HACS): caută **Microlife BP A6 BT**.
2. Instalează integrarea și repornește Home Assistant.

Integrarea este în lista implicită HACS. Dacă nu apare încă la căutare, adaugă
`https://github.com/roabiss/HA-Microlife-BP-A6-BT` la **Custom repositories**, tip
**Integration**.

## Configurare

1. Fă o măsurătoare, ca tensiometrul să pornească Bluetooth-ul.
2. Setări → Dispozitive și servicii: tensiometrul apare la „Descoperite”. Alege **Adaugă**.
3. Opțional, scrie numele persoanelor care îl folosesc.

Prima citire importă tot ce e în memoria aparatului ca istoric. Acele măsurători nu
aparțin nimănui, pentru că nu se mai știe cine le-a făcut.

## Mai multe persoane

- **Persoana curentă**: o alegi înainte de măsurătoare; măsurătorile noi merg la ea.
- **Persoana ultimei măsurători**: dacă a fost selectată persoana greșită, schimbi aici
  și ultima măsurătoare se mută la persoana corectă, cu tot cu statistici.

Numele se schimbă ulterior din **Configurare** → *Persoanele care folosesc
tensiometrul*. Dacă în Home Assistant există persoane, fiecare nume poate fi legat de
una; legătura apare în eveniment (`person_entity_id`) și la senzorii persoanei.

Dacă ștergi un nume, senzorii și statisticile acelei persoane se șterg, iar măsurătorile
ei devin neatribuite; mută-le întâi la altcineva dacă vrei să rămână atribuite. Dacă
sosește o măsurătoare datată în viitor, Home Assistant afișează un mesaj în Reparații:
ceasul tensiometrului este greșit (vezi *Potrivirea ceasului*).

### Cine poate vedea și muta măsurătorile

Orice utilizator din Home Assistant, administrator sau nu, poate vedea măsurătorile
salvate ale tuturor persoanelor și, implicit, le poate muta de la o persoană la alta
(din card, din selector și prin acțiune). Într-o gospodărie de obicei asta se dorește,
dar tensiunea este o informație sensibilă: nu da cont în Home Assistant cuiva care nu
ar trebui să o vadă.

Ca să împiedici ceilalți utilizatori să mute măsurători, un administrator poate activa
**Configurare** → *Cine poate muta măsurătorile* → *Doar administratorii pot muta
măsurătorile*. Toți pot vedea în continuare măsurătorile și pot alege persoana curentă;
automatizările și scripturile nu sunt afectate. Vederea măsurătorilor nu poate fi
restricționată pe utilizator.

### Corectarea măsurătorilor mai vechi

**Configurare** → *Mută măsurători la altă persoană* afișează măsurătorile salvate, cele
mai noi primele. Alegi una sau mai multe și persoana căreia îi aparțin.

Același lucru se poate face prin acțiuni: `microlife_bp.get_measurements` (citește
măsurătorile salvate) și `microlife_bp.assign_measurement` (mută măsurătoarea făcută la
o anumită dată și oră).

## Potrivirea ceasului

Butonul **Potrivește ceasul** trimite tensiometrului ora locală din Home Assistant.
Comanda vine din protocolul unui model înrudit și a fost confirmată pe un BP A6 BT:
apasă butonul cu aparatul pornit și verifică apoi ora de pe ecranul lui.

## Cardul pentru dashboard

Integrarea vine cu propriul card, **Microlife BP**: îl adaugi din lista de carduri a
oricărui dashboard (caută „Microlife”). Nu trebuie instalat nimic și nu se adaugă
resurse. După instalarea sau actualizarea integrării, reîncarcă o dată pagina din
browser, ca să se încarce cardul.

- Sus alegi persoana și perioada (7, 30, 90 de zile, 1 an, tot).
- Caseta de sus arată ultima măsurătoare a persoanei alese, cu evaluarea colorată. Cât
  timp măsurătoarea nu e a nimănui, apar butoane cu numele persoanelor, ca să o atribui
  dintr-o apăsare.
- Tabelul afișează măsurătorile salvate, cele mai noi primele; valorile egale cu pragul
  sau peste el sunt roșii, iar ultima coloană arată evaluarea ca punct colorat.
- Graficul de tensiune arată sistolica și diastolica, cu pragurile ca linii punctate;
  dedesubt este graficul de puls. Pe telefon apar întâi graficele, apoi tabelul.
- Dacă ai persoane configurate, apeși pe unul sau mai multe rânduri și alegi **Mută la**
  ca să dai măsurătorile altei persoane.

Cardul folosește măsurătorile exacte salvate de integrare, nu statisticile pe ore. Din
setările lui alegi tensiometrul, un titlu, pragurile (implicit 135/85 mmHg, limitele
uzuale pentru măsurători făcute acasă), perioada afișată la început și dacă se văd
tabelul și graficele. Pragurile privesc doar cardul; senzorul de evaluare își păstrează
categoriile.

## Graficele cu istoricul

Istoricul importat stă în statisticile pe termen lung, nu în istoricul de stări al
senzorilor (Home Assistant nu poate scrie stări în trecut). Ca să îl vezi, adaugă un
card **Grafic statistici** și alege seria cu numele tensiometrului, de exemplu
*Microlife BP A6 BT Sistolică* sau *Microlife BP A6 BT Ana Sistolică*.

Statisticile sunt pe ore. Mai multe măsurători din aceeași oră apar ca medie, minim și
maxim. Ora exactă a fiecărei măsurători este în atributul `recent` al senzorului
*Ultima măsurătoare* și în eveniment.

## De știut

- Ceasul tensiometrului nu are fus orar; orele sunt considerate în fusul orar al
  Home Assistant, deci ține ceasul aparatului potrivit.
- **Citește acum** funcționează doar cât tensiometrul este pornit, cu simbolul
  Bluetooth afișat.
- La ștergerea integrării se șterg măsurătorile salvate de ea; statisticile rămân.

## Surse, licență, limitări

- Formatul cadrelor și comenzile de încheiere a sesiunii și de potrivire a ceasului au
  fost documentate, pentru un model înrudit, de
  [joergmlpts/blood-pressure-monitor](https://github.com/joergmlpts/blood-pressure-monitor)
  (MIT). Structura înregistrărilor de la BP A6 BT a fost dedusă din capturi de la un
  aparat real; codul de aici este o implementare independentă.
- Codul a fost scris cu ajutorul unui asistent de programare AI (Claude) și
  testat de autor pe un BP A6 BT real, cu proxy-uri Bluetooth ESPHome.
- Licență: [MIT](LICENSE). Software oferit ca atare, fără nicio garanție.
- Microlife este marcă a proprietarului ei. Proiectul este independent și neoficial.
- Nu este un produs medical. Valorile sunt cele salvate de aparat; evaluarea este o
  clasificare simplă a unei măsurători, nu un diagnostic.
