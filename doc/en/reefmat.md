[← Back to the main page](../../README.md)

# ReefMat:
- Auto advance switch (enable/disable)
- Schedule advance
- Custom advance value: lets you select the value of the roll advance
- Manual advance
- Change the roll.
>[!TIP]
> For a new full roll, please set "roll diameter" to the minimum (4.0 cm). The size will be adjusted according to your RSMAT version. For a partially used roll, enter the value in cm.
- Two hidden parameters: model and position, if you need to reconfigure your RSMAT
<p align="center">
<img src="../img/rsmat_ctr.png" alt="Image">
<img src="../img/rsmat_sensors.png" alt="Image">
<img src="../img/rsmat_diag.png" alt="Image">
</p>

### Runaway consumption watch

A mat winding far more than usual is rarely a dirty mat: the roller is chasing
water it cannot drain — a clogged activated carbon bag under the roll, a
blocked return, a sock next to it. The device only sees the water rising above
the mat and keeps advancing, so a whole roll can go in a few hours while the
real cause stays untouched.

A **Runaway Consumption** problem sensor watches for it: it goes on as soon as
more than **Runaway Threshold** cm have been wound over the last **Runaway
Window** minutes. **Recent Usage** is what that window measured, and both
sensors carry the measurement in their attributes (`recent_usage`,
`window_minutes`, `measured_span_minutes`, `samples`, `threshold`).

| Setting | Default | Range |
| ------- | ------- | ----- |
| Runaway Threshold | 5 cm | 0 – 100 cm (0: watch off) |
| Runaway Window | 20 min | 10 – 180 min |

>[!TIP]
> Give the window at least two polls (an RSMAT is read every 5 min), and raise
> the threshold if a heavy feeding sets it off. On the history this watch was
> written from, a healthy mat wound at most 3.7 cm over 20 min, and a mat
> running away behind a clogged carbon bag 20 to 30 cm.

Being a problem sensor, it joins the common alarm of the reef card and is
notified like any other alarm. Its window lives in memory: a restart of Home
Assistant, a new roll or a device that stopped answering starts it again, and
it fills within one window.

### Maintenance tasks
| Task | Default | Range |
| ---- | ------- | ----- |
| Replace activated carbon | 25 days | 2 – 5 weeks |

See the [Maintenance](maintenance.md#maintenance) section.

---

[← Back to the main page](../../README.md)
