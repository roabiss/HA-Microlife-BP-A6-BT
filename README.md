# Microlife Blood Pressure for Home Assistant

Custom integration for the **Microlife BP A6 BT** blood pressure monitor. It reads the
monitor over Bluetooth, locally, through any Bluetooth adapter or ESPHome Bluetooth proxy
that Home Assistant uses. No cloud, no phone app, no code on the ESP.

*Română mai jos.*

> **Status: first version.** The protocol decoding is verified against recordings of a
> real BP A6 BT (82 measurements covering every month of the year) and the integration
> passes its test suite, but it has not yet run for long against a real monitor through
> Home Assistant. Not a medical product; do not base treatment decisions on it.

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
- An event, `microlife_bp_measurement`, for every new measurement.

## Requirements

- Home Assistant 2026.10.4 or newer.
- A Bluetooth adapter or ESPHome Bluetooth proxy **that allows connections**
  (`bluetooth_proxy: active: true`) within range of the monitor.
- Nothing else may connect to the monitor: close the Microlife phone app and remove any
  ESPHome `ble_client` configured for it. The monitor accepts one connection at a time.

## Installation (HACS)

1. HACS → three dots → **Custom repositories**.
2. Repository `https://github.com/roabiss/HA-Microlife-BP-A6-BT`, type **Integration**.
3. Install **Microlife Blood Pressure** and restart Home Assistant.

## Setup

1. Take a measurement so the monitor switches Bluetooth on.
2. Settings → Devices & services: the monitor appears as discovered. Choose **Add**.
   (Or **Add integration** → *Microlife Blood Pressure* while the monitor is awake.)
3. Optionally enter the names of the people who use the monitor.

The first read imports everything in the monitor's memory as history. Those
measurements belong to nobody, because it is no longer known who took them.

## Several people

With names configured you get two selectors on the monitor's device:

- **Current person**: set it before measuring; new measurements go to that person.
- **Person of last measurement**: if the wrong person was selected, change it here and
  the newest measurement moves to the right person, statistics included.

Names can be changed later under **Configure**.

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
person: Ana        # or null
```

## Good to know

- The monitor's clock has no time zone. Times are taken to be in Home Assistant's
  time zone, so keep the monitor's clock set correctly.
- The monitor keeps 99 measurements and then overwrites the oldest. The integration
  keeps its own copy, so nothing already read is lost.
- While the monitor keeps advertising after a measurement it is read again at most
  every 90 seconds.
- **Read now** only works while the monitor is awake (Bluetooth symbol on its display).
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

---

# Română

Integrare pentru tensiometrul **Microlife BP A6 BT**. Îl citește prin Bluetooth, local,
prin orice adaptor sau proxy Bluetooth ESPHome folosit de Home Assistant. Fără cloud,
fără aplicația de telefon, fără cod pe ESP.

> **Stadiu: prima versiune.** Decodarea protocolului este verificată pe înregistrări de
> la un BP A6 BT real, iar integrarea își trece testele, dar nu a rulat încă mult timp
> cu un tensiometru real prin Home Assistant. Nu este un produs medical.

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
- Un eveniment, `microlife_bp_measurement`, la fiecare măsurătoare nouă.

## Cerințe

- Home Assistant 2026.10.4 sau mai nou.
- Un adaptor sau proxy Bluetooth ESPHome **care permite conexiuni**
  (`bluetooth_proxy: active: true`), în raza tensiometrului.
- Nimic altceva nu trebuie să se conecteze la tensiometru: închide aplicația Microlife
  de pe telefon și scoate orice `ble_client` ESPHome configurat pentru el.

## Instalare (HACS)

1. HACS → cele trei puncte → **Custom repositories**.
2. Repository `https://github.com/roabiss/HA-Microlife-BP-A6-BT`, tip **Integration**.
3. Instalează **Microlife Blood Pressure** și repornește Home Assistant.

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
