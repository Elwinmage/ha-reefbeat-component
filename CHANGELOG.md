# UNRELEASED

## MODIFICATIONS

### ReefDose: titration read on what is left in the syringe

- New number **Left in the 1 mL syringe** on each head, next to **Reagent
  used**: type 0.35 mL left rather than work out 0.65 mL used. Both follow each
  other, and the result is computed as before. Unavailable for a test counted
  in drops.

### ReefDose: assisted doses follow the trend

- The proposed dose starts from the current one and the trend of the tests,
  extended to the next test. In range and staying there: the dose is kept. Still
  in range but on the way out: a small change is proposed now.
- The potency of the supplement weighs less: 65 % of the computed change is
  proposed, and the max change is only reached when the parameter is well out of
  its range. In a large tank, the noise of a test was worth many mL.
- The correction was computed over **Correction spread** (3 days) while the dose
  stays until the next test, hence overshoots: it is now spread over your usual
  time between two tests (10 days at most).
- Latest tests weigh more in the consumption; the current dose is confirmed
  within 2 % (5 % before).

## FIXES

# v3.8.0

## MODIFICATIONS

### Fix: devices in double, impossible to delete (#166)

- An installation older than v2.0.0 kept the devices its ReefDose heads and
  ReefRun pumps had then. Those of the heads, named since as the current ones
  are, showed as doubles of them. They held the entities that no longer exist
  (the container volume sensor of a head, a number since v2.0.0), so Home
  Assistant refused to delete them: "Failed to remove device entry, rejected
  by integration". They are now removed when the integration starts, with
  those entities.
- So are the devices left by a setup on which the device did not give its
  hardware id (`/device-info` refused while it restarts or installs a
  firmware): it was then named after its entry title, and a second set of
  devices appeared. The hardware id is now kept in the config entry and used
  whenever the device does not give it.
- A device carrying an entity still provided is never removed. A device left
  aside can also be deleted by hand from its page, even with entities no
  longer provided; one still in use keeps refusing deletion.

### Fix: `redsea.reset_maintenance` on a device named after its hardware id

- The service answered "No active coordinator for serial '<hardware id>'" for
  a device, a head or a pump the device registry names after its hardware id
  (the usual case): it looked for a coordinator whose serial was that id, when
  the serial is the entry title. The coordinator is now the one of the
  device's config entry, and the task is reset under its serial, where the
  maintenance entities read it. The `serial` of the answer is that serial.

### Blueprints: who is notified

- ⚠️ **Check your automations.** The blueprints no longer pick phones from the
  list of mobile devices. An automation made before keeps notifying, but its
  phones now sit in a deprecated field, folded under *Former setting*: open
  the automation, choose your recipients in the new field and empty the old
  one. It will be removed in a later version.
- The recipients of `redsea_alerts`, of the heater test and of the
  relay watch are **notify entities**: a phone, a notify group made as a
  helper, or any other notify entity. A group is opened up into its members,
  so the day you change phone you edit the group and every automation
  follows. Notify actions typed by name are accepted too, for a group declared
  in `configuration.yaml`.
- A phone is still reached through its `notify.mobile_app_*` action, so a new
  alert keeps replacing the previous one (`tag`, `channel`); the other notify
  entities receive the title and the message. That action is registered when
  Home Assistant starts: restart it once after adding a phone, or renaming it
  in the app.
- A recipient that no longer exists (a phone removed from Home Assistant, a
  deleted group) no longer stops the automation: it is left out, the others
  are notified, and a persistent notification names it.
- ⚠️ The heater test shipped is the one of ha-reef-blueprints 1.5.0: each
  heater has its own section, with its switch and its power sensor, in place
  of the two lists. An automation made from an earlier version of that
  blueprint has to be filled in again.

### ReefBeat watch blueprint: alerts are raised again

- ⚠️ **Expect notifications that never came.** Since its v0.2.6 the blueprint
  (`redsea_alerts`) raised no alert at all: it looked for the entities of the
  integration in the wrong place and found none. It is rebuilt (v0.5.0) on
  what the integration exposes, so its first run after the update reports
  what is wrong right now.
- **Abnormal mode** reports any mode outside a list of normal modes you can
  edit (auto, manual, timer, controller, semi-automatic, feeding, maintenance,
  calibration, preview, priming, setup, user test, shortcut off delay). `off`
  is reported after a delay you can set, 5 minutes by default.
- **Problem reported by a device** is new: every problem sensor of the
  integration that is on — a leak, a missing pump or sensor, a head to
  recalibrate, an ATO fault, a regulation alarm… — as the common alarm of
  ha-reef-card gathers them. A sensor that is on in normal use, such as the
  auto regulation of a skimmer, can be excluded on its own.
- **Device alert message** is read from the *Last alert message* sensor and
  sent once, when the message arrives.
- The three calibration sections are gone: calibrations are maintenance tasks,
  notified by the Reef maintenance watch blueprint. An automation made before
  keeps loading; the settings of those sections are ignored.
- An alert that lasts rings the phone once, then is updated silently, instead
  of ringing at every 5-minute check. Excluding a device now also excludes its
  heads or pumps, as the blueprint always said.

### Dose regulation: the dose proposed to whoever records the test

- ReefTank can now ask the heads what a test it records leads to, and send an
  accepted dose back: the integration registers a *dose advisor* for it
  (`hass.data["reeftech_dose_advisors"]["redsea"]`, nothing imported from
  ReefTank, which stays optional). `reeftank.water_test` called with a response
  and `reeftank.dose_advice` return, for each head regulated on the chemistry,
  its current dose and the proposed one (or *dose confirmed*, or *test again*
  for a suspect result); `reeftank.dose_apply` applies an accepted proposal as
  **Apply proposed dose** does. The Reef Colorimeter uses it to show the new
  dose on its screen and let you accept it there. Needs a ReefTank version with
  these actions.
- A proposal is named by what it changes (from which dose to which): one that is
  no longer the pending one — a newer test, another dose set meanwhile, already
  applied or dismissed — is refused, nothing is sent to the doser.
- **Fix — iodine and iron recorded in ReefTank**: ReefTank counts them in ppb,
  the regulation in ppm (mg/L), and the results were read as they were: 60 ppb
  of iodine reached the head as 60 mg/L. They are now converted on the way in
  (the unit of the ReefTank sensor is read), and back when a result is corrected
  from the head. Results already taken in with the wrong scale are put right at
  the next sync. KH, calcium, magnesium, potassium, nitrate and phosphate were
  not concerned.

## FIXES

- Home Assistant 2026.12 no longer logs "uses `DeviceInfo` as a dict"
  warnings at start (#164). The devices of the ReefDose heads, ReefRun pumps
  and cloud aquariums are built as real `DeviceInfo`, read through
  `as_dict()` where Home Assistant has it (dict-style access stops working in
  2027.12). Same devices and identifiers as before: nothing to migrate. The
  ReefDose number entities also lose a device info they built and never used.

# v3.7.0

## MODIFICATIONS

### Blueprints installed with the integration

- The blueprints shipped with redsea — `redsea_alerts`, and the heater test
  (`reef_heater_test`) and relay watch (`reef_relay_watch`) of
  ha-reef-blueprints — are installed when Home Assistant starts, in its
  language (English when a blueprint has no translation), in
  `blueprints/automation/redsea/`. Nothing to import any more.
- An update of the integration, or another language for Home Assistant,
  updates them and reloads the automations; a blueprint you edit or delete is
  left as you made it. A copy imported by URL before (in
  `blueprints/automation/Elwinmage/`) is kept up to date too, never created.

### Dose regulation: tests recorded in ReefTank, and the current dose confirmed

- A test recorded in a ReefTank aquarium (`reeftank.water_test`, or the
  parameters card of ha-reef-card) now reaches the head regulated on that
  chemistry at once: it is checked against the consumption and a dose is
  proposed, as for a test typed on the head. Before, the head showed the new
  value but never proposed anything. A result corrected or deleted in ReefTank
  is corrected or removed here; one that came from ReefTank and is corrected or
  deleted from the head is changed in ReefTank too (`reeftank.water_test_update`
  / `water_test_delete`, with a ReefTank version that has them).
- When the dose computed is within 5 % of the current one, the current dose is
  now proposed again, with the new status **Current dose confirmed**
  (`dose_confirmed`) and `confirmed: true` in the proposal, instead of no
  proposal at all. Applying it sends nothing to the doser and is logged as
  `confirmed`.
- The computation of the assisted dosing (consumption, suspect results,
  proposal, following the ReefTank tests) moved to `regulation_core.py`, with
  no Home Assistant import: ha-aquamedic-component uses a copy of it for the
  assisted dosing of the Reefdoser EVO, so both dosers propose the same doses.

# v3.6.0

## MODIFICATIONS

### ReefMat: the alarm of a roller running away

- A mat winding far more than usual is rarely a dirty mat: the roller is
  chasing water it cannot drain — a clogged activated carbon bag under the
  roll, a blocked return. The device sees only the water rising above the mat
  and keeps advancing, and a whole roll can go in a few hours.
- A new **Runaway Consumption** problem sensor goes on as soon as more than
  **Runaway Threshold** cm (5 by default) have been wound over the last
  **Runaway Window** minutes (20 by default), both editable per mat. The
  **Recent Usage** sensor is what that window measured, and both carry the
  measurement in their attributes (`recent_usage`, `window_minutes`,
  `measured_span_minutes`, `samples`, `threshold`).
- Being a problem sensor, it joins the common alarm of the reef card and is
  notified like any other alarm. The window is kept in memory and starts again
  on a restart, on a new roll, or after a device that stopped answering.
- The `redsea_alerts` blueprint gains its own section for it (v0.3.1, both
  languages): a toggle, an exclusion list, and a message carrying the
  centimetres wound and the window they were wound over. Being a problem
  sensor, the alarm also joins the common alarm of the reef card on its own.

# v3.5.0

## MODIFICATIONS

### ReefRun: the skimmer saying it regulates itself

- A new **Auto regulation** sensor (a problem sensor, one per skimmer pump) is
  on while a skimmer lowers its own speed: it runs under the intensity its
  schedule asks for (over a 2% deadband, a pump left to itself or in feeding,
  preview or maintenance excepted), or reports the `over-skimming` state. This
  is the warning the ReefBeat app shows, so it joins the common alarm of the
  reef card and can be notified like any other problem sensor.
- Its attributes carry `scheduled_intensity`, `running_intensity` and their
  `deviation`, which the reef card draws on the speed schedule.

# v3.3.0

## MODIFICATIONS

### ReefDose: parameters and water tests from the reeftech-catalog

- The regulable parameters (target, tolerance, largest daily correction, step)
  and the titration tests now come from the `parameters` and `water_tests`
  sections of the catalog, like the supplements (built-in snapshots, updates
  with the same *Automatic update* switch; one update entity per section on the
  *ReefBeat catalog* device, formerly *ReefBeat supplements catalog*).
- **Test kit** lists the tests of the catalog for the chosen parameter, named
  like the products; ⚠ marks a test whose table is not verified. **Reagent
  used** (formerly *Reagent reading*) is the amount used, in mL or drops, and
  stops at the end of the table: nothing is extrapolated.
- Kits saved by earlier versions are migrated. Salifert tests now count the
  amount used, not what is left in the syringe. The default magnesium target is
  1340 ppm (optimal of the catalog).
- The test last chosen for each parameter is remembered. `record_measurement`
  takes a `test` and an `amount` of reagent (instead of a `value`) and works the
  result out with the table of the test.
- Needs a catalog `parameters` release carrying `regulation`
  (`min_integration.redsea`).

# v3.1.0

## MODIFICATIONS

### ReefDose: supplements from the reeftech-catalog

- The supplement list (`supplements_list.py`) is gone: supplements now come
  from the `supplements` section of
  [reeftech-catalog](https://github.com/Elwinmage/reeftech-catalog). A new
  supplement is a catalog release, without a new version of the integration
  nor of the card.
- The catalog is checked at start-up then every 12 hours and installed in
  `<config>/redsea/catalog/` (only the entries that changed are downloaded,
  checked, then swapped in one move). It has a config entry of its own,
  *ReefBeat supplements catalog*, created by the first ReefDose (it does not
  hang on one doser among several), whose device holds an `update` entity
  (installed / latest release, notes) and an *Automatic update* switch (on by
  default). Offline, the built-in
  snapshot shipped with the integration is used; entries put in
  `<config>/redsea/catalog_user/` (same layout) override both.
- Bottle visuals are served at `/redsea_catalog/...`, and the card reads the
  catalog through `redsea/catalog` and `redsea/catalog/subscribe`.
- The supplement potencies of the assisted regulation (dose from the label)
  moved to the catalog too, as verified `effects`.
- The catalog runs only when a ReefDose is configured.

# v3.0.1

## MODIFICATIONS

### ReefDose: ReefCare parts as standalone supplements

- The four ReefCare parts (Part 1 to Part 4) can be set alone on a head, as
  in the ReefBeat app once the bundle is split (the heads keep their part).
  They are offered in the supplement select as `Red Sea - ReefCare Part N:
  …`, their container sizes being those of the bundle times the ratio of
  the part. Choosing `RedSea - ReefCare Program` still sets the four heads.
- Selecting `other` in the supplement select makes the text boxes of the new
  supplement available before the call returns (the event was dispatched
  later): a `text.set_value` sent right after it, as the card does when
  renaming a container, no longer hits an unavailable entity.

# v3.0.0

## MODIFICATIONS

### `reef_role` on socket and port switches

- The on/off switches of RSPOWER sockets and RSCONTROL ports now publish a
  `reef_role` attribute (`socket_N_on_off`, `port_N_on_off`), like their
  consumption and mode sensors. A blueprint can tie a switch to its own
  consumption sensor without depending on the install language or on renamed
  entities: the `reef_heater_test` and `reef_relay_watch` blueprints of
  ha-reef-blueprints rely on it.

### Poseidon: ReefWave merged, polled as a safety net only

From the spy runs of 2026-10-30 to 2026-11-03 (a RSWAVE45 0.10.0 in a group:
programs written in the app, feedings, key capture), checked against 81047
polls:

- ReefWave merger: its telemetry (mode, wifi signal) and its states (mode,
  `device_settings`). A program written in the app pushes a `schedule` (its
  hash and uid, not its intervals): the pump is read again; each of the 30
  changes of `/auto` polled came after one. A connection and a feeding program
  read it again too.
- Fully pushed once its program and mode were polled: with the Poseidon
  strategy, the pump (polled every 2 minutes so far) is polled every *Safety
  polling interval*. Its current wave is derived from its program and the
  clock, refreshed with each telemetry.
- Catalogue of the ReefWave: its states and the commands of the app
  (`/auto/init`, `/auto`, `/auto/complete`, `/auto/apply`, `/group`,
  `/group/sync`, `PUT /device-settings`).

### Poseidon: ReefRun merged, `redsea_notification` event

From the spy runs of 2026-10-30 to 2026-11-03 (a return pump and an RSK 900
skimmer: cup full, skimmer calibrated, pump disconnected, schedules and
overskimming changed in the app), checked against every poll:

- ReefRun merger: its telemetry (mode, state, intensity, temperature,
  missing pump of each pump, wifi signal) and its states (pumps, schedules,
  overskimming, full cup sensor, shortcuts) merged into `/dashboard`,
  `/pump/settings`, `/pump/shortcuts`. The intensity of a state is the one of
  the schedule, not the real one of a skimmer driven by its EC sensor: not
  merged. The end of a calibration reads the device again (the dates of
  `/calibration` are pushed by nothing), so does a reconnection, and a
  `notification` (a pump to reconnect: `reconnect_pump` is pushed by
  nothing). Not fully pushed: `is_internet_connected` is not.
- Catalogue of the ReefRun: telemetry, states, `PUT /v2/pump/settings`,
  `POST /pump/*/reset-state`.
- `redsea_notification` event: fired for every alarm a device pushes
  (`full_cup_warning`, `no_pump` of a ReefRun; `sensor_danger_range`,
  `temperature_danger_range`, `aquarium_water_leak` of a ReefControl;
  `stock_level_empty` of a ReefDose), with what the device told.

### Poseidon: ports of a ReefControl toggled in the app

- `POST /port/*/toggle` catalogued: a port of the ReefControl switched on or
  off in the ReefBeat app (spy run of 2026-11-03) no more raises an
  unexpected message.
- The states it pushes (`ports`, `ports_settings`) were already merged; a
  port pushed "off" now consumes 0 at once, as the next poll tells (its
  consumption is pushed by nothing: the one of a port switched on comes by
  the poll).

### Poseidon: daily doses of a ReefDose no more taken from its telemetry

- The `daily_doses` of a head in the telemetry is wrong for a moment: one
  more right after each dose (25 for 24), its `doses_today` on connection
  (overnight spy run of 2026-11-02/03). It is no more merged: it only changes
  with the schedule of the head, which reads the device again.

### Poseidon: ports of the ReefControl, sockets removed from the Power

From a spy run where a socket of the ReefControl Power was removed and a 12V
port of the ReefControl installed and scheduled in the ReefBeat app:

- ReefControl states: `ports` (mode, state) and `ports_settings` (name,
  mode, enabled...) merged into `/dashboard.ports` and `/ports/config`; a
  port of another type than polled (installed, removed) reads the device
  again. A port switched by its schedule pushes its state too (checked at
  23:00:00, "on"); its consumption is pushed by nothing. The schedule of a port is pushed by nothing: the read after every
  write command of the app covers it.
- ReefControl Power: the null consumption pushed for a socket in setup mode
  (removed) is 0, as polled.
- Catalogue: `DELETE /socket/*/config` and `PUT /unsubscribe` of the Power;
  `POST /port/*/install`, `PUT /port/*/schedule`, `PUT /ports/config`,
  `PUT /socket/*/unsubscribe`, `GET /leak/config` of the ReefControl; the
  port fields of its states.

### Poseidon: the guard at connection holds back the known restores only

- A ReefControl crashed (`metrics.fatal_error`) as an ATO probe was
  installed in the ReefBeat app, and reconnected: for 30 seconds, the guard
  held back the commands the app was sending (`DELETE /probe`,
  `POST /ble/off`, `PUT /probe/config`) and raised a repair issue.
- The guard now holds back only the known restores of the cloud (the group
  and schedule of a ReefWave, the food head of a ReefDose); any other
  command passes, written to the logs (`guard_passed` in the spy file). No
  repair issue any more; the option is renamed accordingly.

### Poseidon: ReefControl with probes, paired with a ReefControl Power

From a spy run where the probe of a ReefControl Power was removed, the
Power paired with a ReefControl, and an ORP, EC, pH, temperature, leak and
ATO probe installed, set up and calibrated on the ReefControl:

- ReefControl telemetry: the readings of each probe (value, level, status,
  ec / ppt / sg, temperature, leak detected, ATO water level) merged into
  the probe of `/dashboard` with the same uid; the value of an EC probe is
  the one of its measurement unit. Checked against every poll of the run.
- New `probe` topic (pushed when a reading changes): merged the same way,
  at once rather than at the next telemetry (the level of an ATO probe is
  its water level).
- ReefControl states: mode, link with the ReefControl Power
  (`connected_device`, `cable_connected`), leak mode merged; a probe or a
  port installed, set up or calibrated reads the device again.
- ReefControl Power states: the link with the ReefControl, and the
  temperature probe removed (`DELETE /sensor`), merged.
- Catalogue: the `probe`, `notification` and `calibration-log` topics, the
  states and commands of the ReefControl (probes installed, set up,
  calibrated, offset, removed; leak; pairing), `DELETE /sensor` of the
  Power, and `metrics.fatal_error` (pushed once after a firmware crash).

### Poseidon: ReefControl Power with a temperature probe

From a spy run of a RSPOWER6 1.1.9 whose temperature probe was installed and
set up in the ReefBeat app:

- The `pwr_temperature` of the telemetry (value, status, level: the values
  of the poll, not rounded) is merged into `/dashboard.temperature`. A
  device with a probe is now `FULLY_PUSHED` too (safety polling only).
- Catalogue: the probe fields of the telemetry, and the commands of the app
  (`POST /sensor/install`, `POST /ble/off`, `GET /temperature-probe-info`,
  `GET /temperature`, `GET|PUT /temperature/config`,
  `GET /temperature/subscriptions`, `GET|POST /probe/offset`,
  `GET /sockets/config`).
- Not every setting changed in the app is pushed: the offset of the probe
  (`POST /probe/offset`) is not. In Poseidon mode, every write command of
  the app that the device accepts now reads it again, config included.

### ReefDose assisted dosing: potency of the supplements

- A head holding a supplement of the ReefDose list whose label gives its
  dose gets its potency while none is set (1 mL in 100 L):
  - Red Sea: Foundation A 2 ppm Ca, Foundation B 0.1 dKH, Foundation C
    1 ppm Mg, Colors A 0.03 ppm iodine, Colors B 1.75 ppm K, Colors C
    0.02 ppm iron;
  - Aquaforest Lab: Ca Plus 2 ppm, KH Plus 0.05 dKH, Mg Plus 1 ppm;
  - Brightwell: Reef Code A 0.606 ppm Ca, Reef Code B 0.084 dKH, Calcion
    1.514 ppm, Hydrat-Mg 0.738 ppm, Potassion 0.795 ppm K, Ferrion
    0.038 ppm Fe;
  - Seachem: Reef Calcium 0.48 ppm, Reef Complete 1.6 ppm, Reef Fusion 1
    1 ppm Ca, Reef Fusion 2 0.123 dKH;
  - Tropic Marin: Potassium 1.009 ppm K. Turning assisted dosing on regulates
  the head on what its supplement raises. A head already regulated without
  potency gets it at start, and a proposal from its tests at once. Not the
  powders (it depends on how they are dissolved), the two-parts given as a
  starting dose only (ESV B-Ionic, ATI Essentials Pro, Aquaforest
  Component 1+2+3+) nor NO3:PO4-X (what it removes depends on the
  bacteria).
- The potency is set to 0.001, whatever the parameter (it followed the step
  of the parameter: 0.01 for KH).

### ReefDose assisted dosing: iodine and iron

- Two new regulated parameters, in mg/L (ppm) as the hobby tests give them
  (a Colombo iodine test reads 0.06): iodine (target 0.06, tolerance 0.01,
  at most 0.01 corrected a day, step 0.001) and iron (target 0.005,
  tolerance 0.002, at most 0.002 a day, step 0.001). Translated in every
  language; offered by `redsea.record_measurement` too.

### Poseidon: `POST /head/*/compensate` of a ReefDose is expected

- Sent by the ReefBeat app when a lowered daily dose leaves no dose for
  today (alert `NoMoreDosesManualDoseAlert` of the head settings): it doses
  the rest of the day (`{"volume": mL}`), told by a `dosing-log` of type
  `compensation`. No more "unexpected message" for it.

### Poseidon: the waves of a ReefWave are kept by a key capture

A ReefWave depends on the cloud: its waves and its program live there, and
the cloud pushes its copy to the pump at every connection. The capture
(delete then create the device again) put the program back on the pump
only: a cloud copy lost by the delete wiped it again at the next
connection.

- Before the delete, the custom waves of the aquarium (not the Red Sea
  ones), with the intensities of each pump, are saved in the snapshot with
  the program of the pump. If the library cannot be read, the capture
  stops before deleting anything.
- After the keys: a wave gone is created again (the program uses its new
  uid), a wave that lost the settings of the pump gets them back (the other
  pumps keep theirs); the program is posted to the cloud
  (`/reef-wave/schedule/<hwid>`), then the cloud pushes the programs of the
  aquarium to its pumps (`/reef-wave/<aquarium>/sync`).
- The pump is read again: only if it did not get its program is it written
  directly, as before. The snapshot is kept until the cloud took everything
  back; what was done is listed in the notification of the capture.

### Poseidon: first merger of the ReefControl

From a spy run of a ReefControl still in setup mode (no probe, no port set
up, no state pushed yet):

- Telemetry catalogue of the `reef-control` family: the first telemetry
  with a probe will be reported as an unexpected message, which tells the
  fields of a probe (sample in the issue).
- Telemetry merger: the mode into `/mode` and `/dashboard`, the signal into
  `/wifi`. The probes are not merged yet (always empty so far); every
  pushed state reads the device again (no state merger yet).

### Fix: colour of a ReefLED G1 right after a restart

- The kelvin <-> white/blue conversions of a G1 were built after its first
  fetch, which derives its colour and intensity from its white and blue:
  until the next poll, the colour was the 9000 K fallback (seen on a
  RSLED160: white 32 %, blue 94 % shown as 9000 K instead of about
  21200 K). They are now built before it.

### Poseidon: `metrics.int_dis` of the telemetry is expected

- Pushed once by a device after a loss of its internet access (seen on a
  RSMAT 1.10.2), like `mqtt_dis` and `wifi_dis`: added to the metrics of
  every telemetry catalogue, no more "unexpected message" for it.

### Poseidon: ReefDose at midnight

Checked on the spy runs of the night of 2026-10-30/31 (two ReefDose): at
23:59:53 a doser pushes a state with its daily metrics (merged as it is); its
daily counters come back to zero with the first telemetry after midnight;
its dosing queue, pushed by nothing, is replaced at midnight by the one of
the new day.

- In Poseidon mode, the dosers are read again at 00:01 (Home Assistant's
  time): the queue of the new day, even for a doser whose first dose is at
  noon.
- With that read and the one after each dose, everything that changes on a
  ReefDose comes pushed: once polled, it is only polled every *Safety
  polling interval* (`FULLY_PUSHED`).
- A dose missing from the dosing queue (the one at midnight, which is in no
  queue; a manual dose from the app) gets a start and a duration estimated
  from the flow of its head (volume ÷ flow of its last 20 doses of measured
  duration, at least 3): new `start_estimated` field of `redsea_dose`, of
  the dose history and of the last dose sensor.

### Fix: colour and intensity of a ReefLED G1 in Poseidon mode

- The telemetry of a G1 updates its white and blue, but its colour and
  intensity (light **kelvin_intensity**), which Home Assistant derives from
  them, were only derived again at the next poll: in Poseidon mode they
  stayed those of an earlier time, far from the white and blue shown (seen
  on a RSLED160 in auto mode: white 32 %, blue 94 % shown as 9000 K, 95 %
  instead of about 21200 K, 94 %). They are now derived again with every
  telemetry.

### Poseidon: messages of the ReefBeat app

- In Poseidon mode (any strategy), the answer of a device to a write command
  of the ReefBeat app or of the cloud (`command-response`, paired with its
  command by `uuid`) feeds the **Last message** / **Last alert** sensors and
  the message history, as the answer to a push of Home Assistant does: its
  `message`, its `alert`, or an alert on `"success": false` or an error
  status. The reads of the app (`GET`) are left out.
- New `origin` attribute of both sensors, and field of each history entry:
  `ha` or `reefbeat`.

### Poseidon: history of the doses of a ReefDose

- Every `redsea_dose` is also kept, per device and head, for 30 days (5000
  doses at most), in `.storage/redsea_poseidon_doses`: across restarts and
  recorder purges.
- Each head of a ReefDose with Poseidon keys gets a **Last dose** sensor
  (`poseidon_last_dose`, timestamp, on the head device), available only
  while the doser is in Poseidon mode: the end of the last dose, with its
  volume, type, start, duration and supplement as attributes.
- New action `redsea.get_doses`: the doses, newest first, of a doser, one of
  its heads, or its config entry, optionally by head, over the last days, at
  most a number of them. Read by the ha-reef-card (dose history of a head).

### Poseidon: `redsea_dose` event

- Fired when a ReefDose in Poseidon mode (any strategy) ends a dose, from its
  `dosing-log`: device, head, supplement, brand, type (`scheduled`,
  `manual`), volume, end, and its start and duration when the dosing queue
  polled before it had it (nothing is pushed when a dose starts: its start
  is the time the queue gave it; a manual dose from the app has none).
  Checked on ten doses of a spy run (4 to 19 s each, start found for all).
  A `dosing-log` pushed twice after a reconnection is fired once.
- Poseidon documentation (English, French): merged families, new settings,
  unexpected messages, guard at connection, events.

### Poseidon: what the app changes always reaches Home Assistant

Checked on every write command of the ReefBeat app in the spy runs (RSPOWER,
RSWAVE, RSDOSE, RSMAT, RSRUN, RSLED): each one is followed by a pushed
state, and what it changed comes back through it; the answers of the
commands carry nothing more. Two gaps closed:

- A read again by the poseidon strategy (state not fully merged, family
  without merger, dosing-log) now reads the config sources too: what the
  app changes is mostly settings (`/configuration`, `/device-settings`,
  `/acclimation`, `/moonphase`, `/preset_name/N`, `/auto/N`...), which the
  polling never reads again. A message arriving less than
  `PUSH_REFRESH_MIN_S` after a read is no longer dropped: one more read
  follows at the end of that delay.
- A merger now says "read again" whenever the state tells something it
  cannot write: a field it does not know, or the schedule of a ReefDose
  head (pushed without its intervals nor its time: an interval moved would
  have gone unnoticed). What it can merge is merged anyway. The ReefMat
  merges `auto_advance` and its `device_settings` into `/configuration`.
- Anomaly catalogue: the commands of a ReefDose head changed in the app
  (`validate-settings`, `PUT /head/N/settings`, `compensate/cancel`,
  `GET /bundle/settings`), `metrics.wifi_dis`, and a ReefWave telemetry
  without `active-wave` (pump off).

### Poseidon: ReefMat and ReefLED merged

- ReefMat (`reef-mat`), from a spy run with eleven advances (one manual):
  - state at each advance: `is_advancing`, `last_advance_cause`, the
    lengths (`today_usage`, `total_usage`, `remaining_length`) and the step
    counters into `/dashboard`. `/dashboard` truncates the lengths to 0.1
    (never rounds them up): so does the merger;
  - `rolling-log` (pushed at each advance) merged like a state: its
    `advance_cause` is the only message telling an advance by the EC sensor;
  - telemetry: mode, roll level, days left, lengths, step counters,
    material name, setup date (`+00:00` told as `Z`), wifi signal.
  - The EC readings of `/dashboard` are pushed by nothing: it keeps its
    polling (`reduced_minutes`).
- ReefLED (`reef-lights`) telemetry: the channels Home Assistant reads in
  `/manual` (only those it has: a G2 has others), the fan, the temperature,
  the moon phase, the acclimation, the active program, the mode and the
  wifi signal. No state seen yet.
- Checked by replaying the run: no difference on what is merged.
- Anomaly catalogue: the state a ReefControl Power pushes on connection
  (`attributes`, setup dates, feeding type, temperature settings, time
  zone) and `metrics.res` in the telemetry are known.

### Poseidon: devices protected when they join the relay

- Guard of a new connection (option `connect_guard`, on by default): for
  the first 30 seconds of each connection of a device to the relay, the
  write commands of the Red Sea cloud (`POST`, `PUT`, `DELETE`, and the
  commands that cannot be read) are not forwarded; its reads still are. At
  a first connection through the relay, the cloud may restore an old copy
  of the device settings: a ReefWave lost its whole schedule that way, 3 s
  after connecting (`/auto/init`, `/auto` with a single "No Wave",
  `/auto/complete`). The cloud does it at every connection (a ReefDose gets
  `POST /food-head`, its feeding schedule reset to default; a ReefWave
  `POST /group`, `/auto/init`, `/auto` per interval, `/auto/complete`,
  `/auto/apply`): these known restores are held back silently, only logged;
  any other write command held back raises a repair issue listing it. The
  spy and debug logs mark them all (`guard_blocked`, with `known_restore`
  and the command it would have written, keys masked).
- A device pointed at the relay that never connects to it (it kept its
  session with the Red Sea broker: an RSRUN did, while telling `CONNECTED`
  to the relay) is made to reconnect after 2 minutes: pointed back at the
  Red Sea broker, then at the relay again, twice at most. The spy log
  marks it (`reconnect`).

### Poseidon: ReefDose states and telemetry merged

- Mergers for the ReefDose (`reef-dosing`), written from a spy run of two
  RSDOSE4 3.0.1 with the HTTP answers:
  - telemetry (every 60 s): main mode, and per head the volumes dosed today
    (rounded to 0.1 mL as the device answers them), doses, daily doses,
    remaining days, stock level, recalibration, missed doses into
    `/dashboard`, container volume and today's volume into
    `/head/N/settings`, the wifi signal into `/wifi`. Checked against every
    poll of the run;
  - state: mode, battery, time error, device settings, and per head its
    state, daily dose, supplement, calibration and options. A pushed
    schedule other than the polled one is not merged: it only carries part
    of the schedule and the dosing queue follows it, so the device is read
    again.
- `/dosing-queue` is pushed by nothing, but every dose pushes a
  `dosing-log`: with the poseidon strategy, it reads the device again (at
  most once every `PUSH_REFRESH_MIN_S`), so the queue and the dosed volumes
  follow at once. A ReefDose keeps `reduced_minutes` otherwise.
- Anomaly catalogue of the ReefDose (no anomaly on the recorded runs).
  `rolling-log` (pushed by a ReefMat when its roll advances) and
  `dosing-log` are known topics.
- Telemetry catalogues of the ReefMat, ReefLED and ReefWave (their states
  and commands are not checked yet).
- `group/<family>/<group uid>` topics (ReefWave pumps synced together) are
  known: their messages are sent in clear (base64 of a JSON object padded
  with NUL bytes), decoded in the spy and debug logs and checked
  (`POST /group/sync` known).

### Poseidon: unexpected messages reported

- Every message crossing the relay for a device in Poseidon mode is checked
  against what is known of its family (`poseidon/anomalies.py`), on four
  levels:
  1. unknown MQTT packet type or topic (any family);
  2. unknown command sent to the device (method and URL, numbers as `*`);
  3. state with an unknown field, or a known field with another type;
  4. telemetry with an unknown field, a missing one or another type.
  Only the ReefControl Power has a catalogue yet (levels 2 to 4); it gives
  no anomaly on the recorded runs. `GET /time` and `POST /time` (sent by the
  ReefBeat app when its daylight saving setting changes) are known for every
  device.
- Each anomaly has a signature (hash of its kind, family, topic and key
  differences, never of the values): the same for every user. Its first
  occurrence goes to `logs/anomalies.jsonl` with an anonymised sample
  (hwid, names, network addresses, keys and secrets removed); the next ones
  are counted.
- An unknown command first waits 5 s for what the device made of it: its
  answer (`command-response` of the same `uuid`) and the states it pushed
  meanwhile (at most 5 messages, anonymised) go with it, in the log and in
  the prefilled issue.
- The signature is looked for in the titles of the GitHub issues (only the
  signature is sent, answer kept 24 h), and a repair issue tells what to do:
  open a new issue (link with title, body and label prefilled, sent only by
  the user), follow the open one, update to the version of its
  `fixed-in-x.y.z` label, or read the closed one. A telemetry anomaly only
  gets a repair when the search answered and found nothing.
- Two new options in the Poseidon settings: `anomalies` (detection, on by
  default; off removes its repairs) and `anomaly_search` (GitHub search,
  on by default).

### Poseidon: ReefControl Power states merged

- First merger of pushed states (`poseidon/mergers.py`), for the
  ReefControl Power (`reef-power`), written from a spy run with the HTTP
  answers. With the shadow and poseidon strategies, a socket switched, set
  or renamed, a schedule written or the strip turned off or on in the
  ReefBeat app shows in Home Assistant at once, without waiting for a poll:
  - `mode` -> `/mode` and `/dashboard` (`previous_mode` takes the old one);
  - `sockets.N` -> the socket `N` of `/dashboard` and `/sockets/config`
    (`prev_mode` takes the old mode); its `state` is not merged when the
    push says `unknown` (it always does, where `/dashboard` tells
    `standby` or `on`);
  - `schedule.N` -> `/socket/N/config/schedule`;
  - `feed_schedule`: nothing polled matches it yet, not merged.
- Telemetry merged too (every 60 s): main mode, battery level, and the
  consumption, mode and previous mode of each socket into `/dashboard`
  (mode also into `/sockets/config`), the wifi signal into `/wifi`. The
  consumption may lag a poll by up to a minute after a change (the device
  does not always push a telemetry at once). With the spy and shadow
  strategies, only the last telemetry waits for its comparison.
- Socket state computed as the ReefBeat app does (it never reads
  `/dashboard`): a socket in `schedule` mode is `on` within one of its
  intervals, `standby` otherwise, any other mode `unknown`, on the clock of
  the device itself (`local_time` of its telemetry, its own offset).
  Checked against every polled `/dashboard` of a spy run. Only with the
  strip in `auto` mode and for sockets driven by nothing else (no power
  detector, no sensor): the others keep their polled state.
- Poseidon strategy: a device whose pushed messages cover every value that
  changes (a ReefControl Power without temperature probe nor sensor driven
  socket) is only polled every `safety_minutes` (new option, 60 by
  default, never more often than `reduced_minutes`), as a safety net. The
  others keep `reduced_minutes`.
- `/cloud` of a device in Poseidon mode that is exchanging through the relay
  (traffic within the last 2 minutes) is read every `safety_minutes` only,
  instead of every minute: its traffic says where it is. As soon as it goes
  quiet (rebooting, pointed back at Red Sea), it is read every minute again.

### Poseidon spy: HTTP answers, pause, comparisons

- The spy file records the answer of each HTTP request sent to the device
  (`response`), to tell what a pushed value is in the polled sources. An
  answer equal to the previous one of the same request is not repeated
  (`response_unchanged`); a new spy run starts with whole answers. The
  answer of `/cloud` is never written (`response_omitted`: it holds the
  device keys), and keys, secrets, passwords and tokens are masked in the
  others. The answers are copied as the device sent them, before the
  integration adds to them.
- Fix: pausing the polling of a device let one more poll through (the one
  already scheduled); it is cancelled now.
- Fix: the comparisons of a pushed state found nothing: its values are
  wrapped in `specific_attributes`, absent from the polled sources. The
  wrapper is dropped; a value matched on a shorter part of its path tells
  it (`via`).
- Fix: the reads of `/cloud` Poseidon does through the coordinator were
  recorded with the `integration` origin; they are `poseidon` now
  (`http_origin` context of the API).

### Poseidon: new trident icon

- `redsea:trident` redrawn heavier: barbed outward tines, diamond
  spearhead, chevron guard and pommel (readable at 16-24 px).

### Fix: deprecated `DeviceEntry.config_entries`

- Poseidon no longer reads `DeviceEntry.config_entries` (deprecated since
  Home Assistant 2026.10, removed in 2027.10) but `config_entry_id`, with a
  fallback on the set for older Home Assistant versions.

### Cloud aquarium sensor

- New `aquarium` sensor (diagnostic) on every device linked to a cloud
  account: the name of the aquarium the device belongs to in the ReefBeat
  app, unknown when it is not linked or in no aquarium. Attributes:
  `aquarium_uid`, `cloud_account`, `system_model`, `water_volume`,
  `net_water_volume`. Not on LED groups. Refreshed when the device links to
  or unlinks from its account, and with the device's data; a rename in the
  app shows at the next device refresh.

### Messages: timestamp and history

- `last_message` and `last_alert_message` sensors: new `timestamp` attribute
  (ISO 8601, UTC) telling when the message / alert came; reset by
  `redsea.clean_message`.
- Every message and alert of a device is kept in a history
  (`.storage/redsea_messages_<entry_id>`), all of them, repeated ones
  included. Kept 31 days and at most 500 entries by default, both settable
  in the device settings (`message_history_days`, `message_history_max`).
  The history survives restarts and entry reloads, and is deleted with the
  entry.
- New `redsea.get_messages` service (response only): the history of a
  device, newest first, filtered by `msg_type`, `days` and `limit`. Used by
  ha-reef-card's message history dialog.
- Fix: a successful push no longer clears the last alert; only
  `redsea.clean_message` or a new alert replaces it.
- Fix: `redsea.clean_message` with `msg_type: All` now also clears the
  alert.

### RSDOSE: dose regulation of the heads

- New per-head `regulation_mode` select: `off`, `assisted` or `brine`.
- Bundled heads (Red Sea Complete Reef Care): only head 1 (Part 1) is
  regulated, in assisted mode on the calcium (Red Sea's weekly calcium
  test); the doser derives the other heads from the bundle ratios. The
  `daily_dose` of heads 2-4 is refused while the heads are bundled, as in
  ha-reef-card.
- Assisted dosing: set a target (KH, Ca, Mg, K, NO3, PO4), the supplement
  potency (unit/mL/100 L) and record test results (`regulation_measurement`
  + `regulation_record`, or the new `redsea.record_measurement` service).
  From the results and the volumes actually dosed, the tank's consumption is
  estimated and a new daily dose proposed (`regulation_proposed_dose`),
  applied only with `regulation_apply`. The correction is spread over a few
  days, capped per day, and a dose moves at most `regulation_max_change` %
  at a time. A result far from the prediction asks for a retest.
- Brine: new supplement "DIY - Brine" in the supplement list, the only one
  offering the salinity regulation (`regulation_mode`: off / brine on a brine
  head, off / assisted on any other); taking the brine off a head stops its
  regulation. The head holds a brine (g/L); a salinity sensor (RSCONTROL EC probe
  or any sensor in ppt, mS/cm or SG) is sampled every 10 minutes and Home
  Assistant sends manual doses (1 mL minimum) to hold the target salinity
  (default 35 ppt): learned salt loss plus a correction, capped per day
  (halved without a refractometer check for 45 days). Nothing is dosed while
  Home Assistant is down. Switching a head to brine mode switches its own
  schedule off: the whole plan is dosed by Home Assistant (a schedule the
  user switches back on is taken into account).
- Brine start: the salinity is sampled as soon as the brine mode and the
  sensor are set, and the regulation starts after 6 samples (1 hour); until
  then the status is `waiting_data` with `samples` / `samples_needed`, and
  `brine_salinity` shows the current reading (`averaged` attribute false)
  instead of nothing.
- A supplement changed on a head (brine put on or taken off) is seen on the
  next read of the doser: the regulation mode offers the right modes and
  the status follows at once (until then, until the next change of the
  regulation or a restart).
- Alarms (`regulation_alarm` binary sensor and `redsea_dose_regulation_alarm`
  event): too salty for 24 h, salinity not recovered after 3 days, sensor
  lost for 2 h, probe recalibration required.
- Refractometer check: a salinity recorded in brine mode is compared with
  the probe; within `salinity_check_tolerance` it marks the new RSCONTROL
  maintenance task `control_probe_refractometer_check` (monthly) done,
  otherwise the regulation pauses until the EC probe is calibrated again.
- Tank volume: the user's value, else the `water_volume` sensor of the
  reeftank aquarium holding the doser (the doser or a head placed on its
  views, or linked to the doser's cloud aquarium; reeftank stays optional),
  else the net water volume of the ReefBeat cloud aquarium of the doser.
- Brine concentration defaults to 200 g/L.
- Dosed volumes come from the doser's `/daily-log` (7 days, new config
  source), kept 180 days in `.storage/redsea_dose_regulation_<entry_id>`.

### Cloud aquariums for the aquarium view

- New WebSocket command `redsea/aquariums`: the aquariums of every ReefBeat
  cloud account (name, model, series, dimensions in cm, volumes) with the
  Home Assistant devices that belong to them and their feeding shortcut
  switches. The aquarium view of ha-reef-card (with the reeftank
  integration) uses it to pre-fill a new aquarium and filter its device
  tree.
- `websocket_api` added to the manifest dependencies.

## FIXES

- Faster start: the entities are no longer updated before being added
  (`update_before_add`). That update asked each device for a full poll,
  after a 2 s pause, right after the one that had just filled the cache:
  every platform waited for it ("Setup of … platform redsea is taking over
  10 seconds"), and each device was polled twice in a row. The entities
  take their state from the cache, read just before.
- A number restored at start no longer hides the value the device just
  gave: only a value Home Assistant keeps itself (`$.local…`, such as the
  manual dose volume) is restored over the cache, a value of the device
  only when the device told nothing for it. A restored value used to stay
  until the next poll, and for good in a config source (device settings,
  LED offset…), which the polling never reads again.

- Cloud aquariums: the devices of an aquarium are found with
  `async_get_devices` instead of the deprecated `async_get_device` (device
  identifiers are only unique within a config entry; it stops working in
  Home Assistant 2027.8).

# v2.7.0

## MODIFICATIONS

### RSWAVE

- The `wave_type` sensor carries the whole day program in a `schedule`
  attribute (the intervals of `/auto`, an empty list when unknown), so
  ha-reef-card draws the day without its own request.
- Wave library and day program services, for the card's editors:
  - `redsea.wave_library`: waves of the pump's aquarium (cloud library) with
    its own intensities, the loaded pumps using each wave, the pump's group;
    without a cloud account, the waves of its own program;
  - `redsea.wave_library_save`: create (POST `/reef-wave/library`) or update
    (PUT `/reef-wave/library/<uid>`) a wave; the shape is shared, the
    intensities are the pump's (a new wave gives them to the whole group);
    the programs using an updated wave are posted again; Red Sea waves and
    taken names are refused;
  - `redsea.wave_library_delete`: DELETE `/reef-wave/library/<uid>`, refused
    for a Red Sea wave or a wave a loaded pump's program uses;
  - `redsea.wave_program_save`: POST `/reef-wave/schedule/<hwid>` for each
    pump of the group (same slots, each pump's intensities), or the local
    `/auto` handshake without a cloud account.
- A ReefWave group (grouped ReefWaves of the aquarium, cloud device list)
  refuses a write when one of its pumps is not loaded or not answering, as
  the ReefBeat app does (`wave_group_member_unavailable`); all refusals are
  translated Home Assistant errors.
- `redsea.wave_preview` / `redsea.wave_preview_stop`: run a wave on the pump
  for 1 to 10 min (local `/preview`), then back to its program.
- `redsea.wave_pump_set`: this pump's direction and intensities in the
  current wave, as the app lets each pump of a group run it its own way:
  its pump_settings of the wave (even a Red Sea one, shape untouched) and the
  direction of its current slot; the other pumps are left as they are.
- ReefWave groups, as in the ReefBeat app (all the grouped ReefWaves of an
  aquarium form one group, cloud only):
  - new switch `wave_grouped`: POST `/device/<hwid>/group` or `/ungroup`; a
    pump joining goes last (POST `/device/manage`); unavailable without a
    cloud account;
  - `redsea.wave_group_order`: order of the pumps of the group (POST
    `/device/manage`, `group_index`), every pump listed once;
  - `redsea.wave_group_set` (`grouped`: true / false): group or ungroup a
    pump, as the switch, for the card's program editor; `redsea.wave_library`
    also answers `grouped` (None without a cloud account);
  - every loaded ReefWave is refreshed after a change of group.
- New `linked_waves` sensor: number of pumps in the ReefWave group, with the
  list in its `waves` attribute (hwid, name, model, entry_id, available).
- New `redsea:wave-uniform`, `wave-random`, `wave-regular`, `wave-step`,
  `wave-surface` and `wave-none` icons: the wave type pictograms of the app.

### VIRTUAL LED (groups)
 - `linked_leds` sensor: each lamp of the `leds` attribute also gives its
   sunrise `offset` (minutes, staggered sunrise; None for a lamp without
   `/offset`), shown by the card under the lamp's name.
 - A virtual LED is now a group, as the "grouped" LEDs of the ReefBeat app:
   a shared value set on one of its lamps (manual channels, kelvin /
   intensity, mode, timer, programs, acclimation, moon phase) is applied to
   every lamp of the group. Per-lamp settings (name, Wi-Fi, cloud,
   firmware, identify, reset...) stay on the lamp.
 - A group write is refused when a lamp of the group is not loaded or does
   not answer (translated error naming the lamps): nothing is sent, the
   lamps stay in sync, as the app does.
 - White/blue cannot be set on a group holding a G2 lamp (translated
   error): use kelvin / intensity.
 - Members are kept as an ordered list of config entries
   (`members`); the order is the group order of the app (staggered
   sunrise, coming next). Options flow: choose the LEDs (a LED belongs to
   one group at most), then their order.
 - Config entry 1.2: the legacy `linked` mapping is migrated.
 - Members announce themselves on load/unload (dispatcher signals): a lamp
   reloaded on its own is no longer driven through a stale coordinator.
 - Staggered sunrise, as the app: switch `staggered_sunrise` and number
   `staggered_delay` (1-15 min, 10 by default) on the virtual LED; each lamp
   starts its day `delay x position` minutes later (`POST /offset`, which
   replaces the value). Written again when the members or their order
   change, once all the lamps are there; a lamp leaving the group gets 0.
   Kept in a per-group store (`redsea.group.<entry_id>`).
 - New number `sunrise_offset` (minutes) on each ReefLED answering
   `/offset` (probed at startup).
 - Weather program: the lamps of a group share the group's one. Turned on
   or set on any lamp of the group, it is on and set for all of them, and
   each lamp gets its own weather week; the nightly run is done once, by
   the group.
 - What blocks a group write, as the app: a lamp not loaded, not answering,
   or in a mode the group cannot drive (off, or held by a shortcut); a lamp
   out of service in the app is left out of the writes, the checks and the
   staggered sunrise.
 - Round trip with the ReefBeat cloud (lamps of one model, one aquarium,
   one account): the group, its order and its staggered sunrise are written
   (`POST /device/manage`, `PUT /aquarium/<uid>/group/<model>`, the offsets
   by `PUT /device/<hwid>`) or taken from the app, whichever changed since
   they were last in sync; both changed is a conflict.
 - Repairs: no cloud account for a group the app could hold (add it, or
   keep the group local); a group of several models whose lamps are still
   grouped in the app (ungroup them there); a conflict (keep Home
   Assistant's group or the app's).
 - Each lamp of a group has the `linked_leds` sensor too (its group's lamps,
   in order), for the card.
 - A new virtual LED starts with the lamps the ReefBeat app groups (options
   flow, in the app's order); at its first synchronization the app's order
   and staggered sunrise are taken. The cloud group of a model is named in
   lower case, as the app does ("rsled160").
 - Discovered devices: a group of the ReefBeat app (at least two lamps
   loaded in Home Assistant, one model, one aquarium) that no virtual LED
   drives is proposed as a new virtual LED (integration discovery, shown
   in "Discovered"), with its lamps in the app's order. Proposed again if
   its virtual LED is deleted; "Ignore" keeps it ignored.

### REEFLED acclimation and moon phase
 - Changing the acclimation duration or start intensity, or the moon day,
   now reads `/acclimation` (or `/moonphase`) back from the lamp, on each
   lamp of a group: these are "config" sources, a plain refresh left the
   sensors (remaining days, current factor, moon day...) as they were and
   took the number back to its former value.
 - Optimistic: turning the acclimation or the moon phase on or off, or
   changing their settings, shows at once what the lamp makes of it
   (acclimation: days left = duration, current factor = start factor, or
   stopped; moon: today's moon day, its intensity, days to the full and new
   moon), on each lamp of a group; the lamp is then read back.
 - In a group, turning the acclimation or the moon phase off on one lamp
   (`DELETE`) now turns it off on every lamp of the group, as turning it on
   already did.

### REEFLED G1 colour and intensity
 - The colour temperature and intensity set on a G1 are kept as set while
   the lamp reports the white/blue levels they give. Derived back from
   these whole levels, the intensity drifted down by one each time the
   colour was changed with the intensity compensation on (50, 49, 48...),
   and the colour temperature moved (10000 K read back as 9960 K).

### REEFLED library: renaming a program
 - New service `redsea.led_library_rename` (`uid`, `name`): renames one of
   the user's programs in the cloud library, its curves kept, then every
   day of the week named after it on the lamp and on each lamp of its
   group (a G1 day with the app's stamp, a G2 one bare), paced, with the
   progress shown as for a week being written. A Red Sea program, or a
   name already used, is refused.

### REEFLED weather program in the ReefBeat library
 - The weather week is kept in the ReefBeat library as programs of the
   user, one per weekday ("GPS 1" Monday ... "GPS 7" Sunday), added once
   then updated each time the week is written to the lamps (every
   `refresh_days`, on a changed setting, or when the lamp lost it). Each
   day of the lamp is named after its program, as the app names library
   programs, so the app shows the lamp playing programs it knows. They are
   removed when the weather mode is turned off. A lamp linked to no cloud
   account only gets its week. The programs were named "Weather" and were
   not in the library; lamps holding them are written again once.

### REEFLED weather program kept on the lamp
 - A lamp in weather mode that no longer holds the weather week (reset,
   restarted from its own programs, programmed from the ReefBeat app: seen
   from the name of its programs) is written the week again, a minute
   after it is set up and at the nightly run. It was left playing its own
   program under a weather mode shown as on.

### REEFLED G2 manual levels
 - A G2 is now written its colour temperature, intensity and moon only
   (`POST /manual` and `/timer`), as the ReefBeat app does: its white and
   blue levels are computed by the lamp and read only. The whole `/manual`
   was sent back as read, white and blue included.

### REEFLED weather program
 - The requests written to a lamp are paced (2 s, `WRITE_DELAY_S`): a
   ReefLED answers late, or not at all, to a command sent too soon. The
   progress of a week being written is on `weather_program` (`writing`:
   `{done, total}` days).
 - Colours chosen by the user for the weather days (setting `colors`,
   `{weekday: [{at, k}]}`, `at` from the rise 0 to the set 1): they replace
   the colours of the lamp's own program (a G1 converts them with its own
   table).

### RSPOWER
 - Two maintenance tasks, the first ones of the power center: *Visual
   inspection* (1 month by default, 1 to 3 months) and *Remove dust and salt
   deposits* (3 months by default, 2 to 4 months). Red Sea publishes no
   upkeep schedule for it: they follow general reef-keeping practice.

# v2.6.3

## MODIFICATIONS

### RSCONTROL
 - ATO module (the Red Sea ATO kit: a pump on a 12V port and an ATO probe),
   from a capture of the app installing it and its code. The per-port ATO
   entities built so far read RSATO+ fields and are replaced: a port holding
   the kit is of type `ato`, and its `/dashboard.ports` entry carries
   `auto_fill`, `today_volume`, `volume_left`, `is_pump_on`,
   `last_pump_on_cause` and `uid`, its `mode` reporting the module's faults
   (`missing_pump`, `stalled`, `empty`, `timeout`, `leak`,
   `port_malfunction`, as the app's `ControlPort.getAtoError` reads them).
   - New options-flow step **Install the ATO module** (once an ATO probe is
     installed and a port is free), following the app's wizard:
     `POST /port/<n>/install {"uid", "type": "ato"}`,
     `POST /ato/update-volume {"volume"}`, `PUT /ato/configuration
     {"volume_left", "port_index", "hose": {"length", "height"}, "auto_fill",
     "notify", "rvm_enabled"}`, then `PUT /ports/config` naming the port
     `ATO Module` and handing it the hub's button.
   - `/ato/configuration` is polled (as a config source) only while a module
     is installed; its `PUT` answers the whole configuration, which replaces
     the cached one at once.
   - Entities of the module's port: sensors `port_N_ato_status` (`ok` or the
     fault), `port_N_today_volume`, `port_N_volume_left`,
     `port_N_last_pump_on_cause`; binary sensors `port_N_is_pump_on`,
     `port_N_ato_fault`; switches `port_N_ato_auto_fill`,
     `port_N_ato_volume_monitor` (`rvm_enabled`), `port_N_ato_notify`,
     `port_N_ato_temp_log`; numbers `port_N_ato_volume_left`
     (`POST /ato/update-volume`), `port_N_ato_hose_length` /
     `port_N_ato_hose_height` (cm), `port_N_ato_flow_rate` (pump flow rate
     override, `pump_override.flow_rate_override` in mL, 0.2 to 4 L/min as in
     the app, 0 back to default: `-1`); buttons `port_N_ato_resume`
     (`POST /ato/resume`, available only during a fault),
     `port_N_ato_manual_pump` and `port_N_ato_stop` (from the app's code).
   - The `port_N_state` of the module's port follows its pump (`on` /
     `standby`): the hub reports no `state` for it.
   - Uninstalling the module's port removes its entities (from the
     registry, at once): from Home Assistant, the card or the ReefBeat app
     (seen on the next poll), or while Home Assistant was stopped (at
     setup). A module installed outside the options flow reloads the entry
     so its entities are built.
   - An ATO probe added from Home Assistant is named `ATO Temp. <uid>`, as
     the app does (`Temp. osmolateur 24E` in French).

# v2.6.0

## MODIFICATIONS

### RSPOWER
 - Calibration against a reference temperature (number
   `temperature_calibration`) replaces the `temperature_offset` number, as
   on the RSCONTROL probes (see there). `temperature_offset` is purged from
   the registry.
 - Optimistic updates for installing or removing the local temperature
   probe and unpairing the hub (see RSCONTROL).
 - `power_temperature` carries `ranges` (`[acceptable_low, desired_low,
   desired_high, acceptable_high]`, from `/temperature/config`) and `level`
   (from `/dashboard.temperature.level`), as the hub probes do, so a card
   draws its level the same way.

### RSCONTROL
 - New service `redsea.probe_calibration` to calibrate a pH or EC probe
   point by point, one step per call, as the ReefBeat app drives the hub
   (from its code, not captured yet): `enter`
   (`POST /probe/calibration-enter {"time"}`), `point`
   (`POST /probe/calibration-point-start {"point": LOW|MID|HIGH,
   "solution_value", "solution_rated_temp"}`, the temperature for pH only),
   `status` (`GET /probe/calibration-status`, returned to poll:
   `calibration_status`, `time_left`, `stability_progress`) and `exit`
   (`POST /probe/calibration-exit`, then the hub is read back). Addressed by
   config entry like `redsea.request`.
 - Calibration of the embedded temperature of pH, EC and ATO probes
   (number `probe_temp_calibration`, °C), the same way: it goes through
   `/probe/offset?type=<ph|ec|ato>&uid=…`, captured on pH and EC (adds too,
   and moves `temp_value`). Its date is not the probe's calibration date.
 - Calibration against a reference value replaces the offset numbers:
   `probe_orp_calibration` (mV) and `probe_temperature_calibration` (°C) per
   probe show its reading; with the probe in a solution or water of known
   value, setting the number to that value reads the probe again and moves
   its offset by `reference - reading`, as the ReefBeat app's ORP validation
   does, so the probe then reads the reference. The `probe_offset` numbers
   are removed, and purged from the registry.
 - `/probe/config` is read again when a probe appears or its
   `last_installation_date` changes. Reinstalling a probe resets its settings
   on the hub (an ORP probe goes back to `[100, 200, 400, 480]`); installed
   from the ReefBeat app, the integration kept the old ranges while the hub
   judged the level against the new ones (a card's bar and dot disagreed).
 - ORP probes get the date of their last validation (sensor
   `probe_last_adjustment`), read from `GET /probe/offset?type=orp&uid=…`
   (`{"offset", "last_adjustment_date"}`).
 - `POST /probe/offset` *adds* the posted value to the current offset
   (captured on an ORP probe: 1 + 35 = 36, 36 + 20 = 56, 56 - 55 = 1) and
   the readings include it. Every offset write posts the correction only,
   reads the offset back, and posts the full offset if a hub replaced it
   instead (not captured yet for a temperature probe).
 - Calibration reminders are dated by the hub: a pH or EC probe calibrated
   from the ReefBeat app (`/dashboard.probes[].last_adjustment_date`) or an
   ORP probe validated (`/probe/offset` `last_adjustment_date`) marks its
   calibration task done at that date. The task only moves forward, so a
   later press of its button is kept.
 - Probe calibration reminders follow Red Sea's official intervals: pH every
   3 months (was monthly; its interval is now set in months, number
   `maint_control_probe_calibration_ph_interval_months` replaces
   `..._interval_weeks`), ORP every 6 months (was 2) and a new salinity (EC)
   calibration task every 2 months (button, interval and notification switch
   per EC probe). Temperature probes still get no calibration reminder.
   Only the defaults change: an interval already set by the user is kept,
   so a pH or ORP interval chosen under the old ranges should be set again.
 - Leak probes tell where the water comes from. `/dashboard` only has the
   boolean `detected`; the origin is in the probe's own reading
   (`GET /probe?type=leak&uid=…` → `leak_status`: `dry`,
   `aquarium_water_leak` or `rodi_water_leak`, and `ec`, the conductivity it
   measured), as the ReefBeat app models it (ControlLeakStatus). Each leak
   probe gets a `probe_leak_status` sensor (dry / aquarium water / RO/DI
   water) and a `probe_leak_conductivity` diagnostic sensor. A probe is read
   on its own as soon as it turns wet, once per leak; its "read value"
   button reads it too.
 - Fix: reading a leak probe on demand ignored a wet answer: only `dry`,
   `wet`, `leak` and `detected` were understood, not the firmware's
   `aquarium_water_leak` / `rodi_water_leak`.
 - Fix: a leak probe added from Home Assistant stayed in `status: setup` —
   not shown by the app, reporting nothing. Its install now follows the
   app's sequence: `POST /probe/install`, `GET /probe/info`, `POST
   /ble/off`, then `PUT /leak/config` (buzzer, leak detector, notification
   on, emergency shutdown off) and `PUT /probe/config` with its name
   (`Leak <uid digits>`, as the app names it). Every probe type now reads
   `/probe/info` after its install, as the app does.
 - Optimistic updates: an accepted write is shown at once, before the
   settle delay and read-back that follow it; the read-back corrects it if
   the device did not apply it. Covers the 12V ports as the card writes them
   through `redsea.request` (mode, name and power in `/ports/config`, probe
   rule in `/ports/subscribe`, install, uninstall), the port uninstall
   button, and pairing / unpairing the power center — both ends at once when
   the power center is set up too (pairing only when a single free power
   center makes it certain which one).
 - A failed GET no longer dumps the whole cached device data into the debug
   log: only the URL, status and reason are logged.
 - Fix: leak probe sensors were removed at every start-up ("Removing orphaned
   probe entity …_leak"). Their unique_id lacked the probe type
   (`probe_{uid}_detected`), so the orphan purge did not recognise them as
   belonging to a current probe. They are now keyed
   `probe_leak_{uid}_detected`; an existing entry is migrated before the
   platforms load, so the entity_id and its history are kept.
 - Every ReefSense probe entity (sensors and the leak `binary_sensor`) now
   carries `probe_uid`, `probe_type` and `probe_index` state attributes. All
   probes of a type share the same translation keys, so these attributes are
   the only way for a card to group a hub's entities per probe;
   `probe_index` is the probe's position in `/dashboard.probes`.
 - The measurement sensors (main value and embedded temperature) also carry a
   `ranges` attribute, `[acceptable_low, desired_low, desired_high,
   acceptable_high]`, read from `/probe/config` (`temp.ranges` for the
   temperature).
 - Every per-port entity of the 12V ports (sensors and ATO binary sensors)
   carries a `port` attribute (0-based), for the same reason.
 - Every entity of a 12V port (switch, name, ATO buttons and numbers
   included) now carries the `port` attribute, not only the sensors: both
   ports share their translation keys, so it is what tells a card which port
   an entity drives. The keys themselves are unchanged.
 - The `port_N_mode` sensor carries what a card needs to edit the port, as
   `socket_N_mode` does on a power center: `config` (the whole
   `/ports/config` entry, `power_on_percent` included), `schedule` and
   `sensor_config` (the hub's probe rule for the port, from the `internal`
   part of `/subscription-info`, else the `sensor` field of the port entry
   when it names a probe — the app's own `{default_state, app_cache}` there
   is not a rule),
   with `sensor_source: control`.
 - A port's schedule is read back from `GET /port/<n>/schedule`, only while
   the port is in `schedule` mode (from `/dashboard` on polls, from
   `/ports/config` after a config refresh): an uninstalled port answers 503
   and a port on, off or probe-driven does not use it. The source is
   registered when the port switches to schedule, fetched at once, and
   dropped when it leaves that mode.
 - The probe settings (range bounds, EC unit, temperature offset, buzzer /
   notify / enabled / maintenance switches, "read now" button) carry
   `probe_uid` and `probe_type` too, so a card can open the settings of one
   probe. They carry no `probe_index`: these attributes are set once at
   setup, and only the measurement sensors track the live position.

# v2.5.0

## MODIFICATIONS

### RSATO
 - New `buzzer_enabled` switch on the RSATO+: enables/disables the leak alarm
   buzzer. Reverse-engineered from the Red Sea Android app
   (`ATODevice$Keys$Configuration$Buzzer`), pushed as
   `{"buzzer": {"enabled": <bool>}}` on a PUT to `/configuration`. The key is
   omitted from the payload when the device has not reported it, since the
   firmware merges partial configurations.
 - The switch replaces the read-only `binary_sensor.buzzer_enabled`, which
   reported the same firmware setting from `/dashboard`. **Breaking**: that
   entity is gone; use the switch, which now reads from `/dashboard` too and
   so keeps following changes made in the Red Sea app.
 - Same treatment for the leak probe's arming flag: the read-only
   `binary_sensor.enabled` becomes a switch (`leak.sensor_enabled` on
   `/configuration`, read back from `/dashboard.leak_sensor.enabled`).
   **Breaking**: the binary_sensor is gone, the switch keeps its
   `enabled` translation key and label.

### BUTTONS
 - Every generic button now reads the device back after its action, as the
   dose, run and wave button entities already did. **Fixes** the ATO fill and
   stop-fill buttons leaving `is_pump_on` stale until the next scan interval.
 - New `optimistic` field on `ReefBeatButtonEntityDescription`: values written
   into the cache as soon as the command is accepted, so entities move on the
   press instead of on the read-back a couple of seconds later. Used by the
   ATO fill and stop-fill buttons for `is_pump_on`; the refresh that follows
   replaces the guess with what the device reports.

### ALL DEVICES
 - New `fetch_data` button on every device, next to `fetch_config`. It forces
   an immediate read of the polled "data" sources instead of waiting for the
   scan interval, where `fetch_config` only covers sources typed "config".
   Offered whatever `live_config_update` is set to, since data sources are
   polled either way.

### RSATO polling
 - `/configuration` is now a polled "data" source instead of an on-demand
   "config" one. It carries `auto_fill`, which the device does not report on
   `/dashboard`, so the switch used to stay stale until someone pressed
   `fetch_config`. Costs one extra GET per cycle on the LAN; `fetch_config`
   no longer covers this source, since that button only refreshes sources
   typed "config".

### SWITCH
 - New `push_source` field on `ReefBeatSwitchEntityDescription`, for a setting
   read at one endpoint and written at another. Defaults to the source named
   in `value_name`, so every existing switch is unchanged.

### CONST
 - New `ATO_BUZZER_ENABLED_INTERNAL_NAME`.

### TRANSLATIONS
 - New `entity.switch.buzzer_enabled` key in the 8 locales and `strings.json`;
   `entity.binary_sensor.buzzer_enabled` removed with its entity.

## FIXES

### RSCONTROL probes
 - The probe-scoped maintenance tasks were built by `button.py` and
   `switch.py` as a single device-level entity, without the `{probe}`
   translation placeholder their names require, which HA reported as a
   name/placeholder mismatch. They now fan out per ReefSense probe through
   `iter_maintenance_probes()`, as `number.py` already did.

### ENUM sensors
 - An ENUM sensor whose device reported a value outside its `options` raised
   `ValueError` on every state write, killing the entity and every other
   listener of the same coordinator. Seen on `port_N_last_pump_on_cause`,
   which an RSCONTROLPRO ATO port reports as `unknown` -- a reserved HA state
   that can never be an option. Unlisted values are now reported as unknown.

# v2.3.0

## NEW DEVICES

Adds read-only support for the new ReefControl family:

 - **RSPOWER6 / RSPOWER8** — ReefControl Power smart center (6 or 8 AC sockets).
   Exposes per-socket name, mode, state and consumption, plus battery level,
   temperature and pairing status to the ReefControl hub.
 - **RSCONTROLPRO / RSCONTROLLITE** — ReefControl hub for ReefSense probes.
   Exposes per-port (12V DC) name, mode, state, type and consumption, plus
   cable-connected, leak-detector, buzzer status and pairing status to the
   ReefControl Power center. Pro has 2 ports, Lite has 1.

Write endpoints (per-socket on/off, mode change, probe calibration) are **not
yet reverse-engineered** — only monitoring is available at this stage. Sniffs
of real device traffic are welcome to unlock write support in a later release.

## MODIFICATIONS

### CONST
 - New `HW_POWER_IDS`, `HW_CONTROL_IDS`, `HW_POWER_SOCKET_COUNT`,
   `HW_CONTROL_PORT_COUNT`, `POWER_SCAN_INTERVAL`, `CONTROL_SCAN_INTERVAL`.
 - `HW_DEVICES_IDS` extended so LAN auto-detection picks up the new models.

### API
 - New `ReefPowerAPI` and `ReefControlAPI` classes (both register
   `/configuration` as a config source).

### COORDINATORS
 - New `ReefPowerCoordinator` (with `socket_count` derived from hw_model)
   and `ReefControlCoordinator` (with `port_count`: 1 for Lite, 2 for Pro).
 - `get_model_type()` maps to `reef-power` / `reef-control` for firmware URL
   resolution against the cloud.

### PLATFORMS
 - `sensor.py`: new `POWER_SENSORS` and `CONTROL_SENSORS` static descriptions,
   plus dynamic per-socket / per-port sensors.
 - `binary_sensor.py`: new `POWER_SENSORS` and `CONTROL_SENSORS` for internet,
   pairing, cable, buzzer, leak-detector and per-socket enabled flags.

### TRANSLATIONS
 - New keys in `en.json` and `fr.json` for the new sensors and binary sensors.

# v2.0.1

CLOUD: Correct #63 - Cant log to redsea account

# v2.0.0

> [!CAUTION]
>  CLOUD, RSDOSE and RSRUN users: you have do delete and recreate your devices.

## GENERAL

### Compatibility with the new ha-reef-card
<img src="https://raw.githubusercontent.com/Elwinmage/ha-reef-card/refs/heads/main/doc/img/rsdose/rsdose4_ex1.png" />

Follow this link to install it:

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Elwinmage&repository=ha-reef-card&category=plugin)

### Big code refactoring thanks to @roblandry
Because the device id creation changed to be compliant with HA standards, RSDOSE and RSRUN users will see double sub-device with half empty. Remove your device and recreate it.

### New icons for your HomeAssistant

<img src="doc/img/icons_feeding_maintenance.png"/>
<img src="doc/img/icons_devices.png"/>

## MODIFICATIONS

### ALL
 - Use strandard HA translations method for all devices and entities.
 - Add check_translation utility
 - Add de, es, it ,pl and pt languge support.

### CLOUD
- Add schortcut support.
- Correct scan_interval.

### RSATO
- Remove ato_mode.

### RSDOSE
- Correct supplement is_name_editable for specific supplement
- Add support of supplement display_name modification
- Add size for supplements

### RSLED
- Remove death code.

### RSMAT
- Correct #60. Since firmware update schedule time is in seconds and not more in minutes.

### RSWAVE
- Correct load preview.

### Icons
 - Add personnal icons for redsea domain.

