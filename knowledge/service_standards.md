# Traveller touchpoint service standards (v3)

Machine-readable standards. Format:
`- ID | touchpoint=<id or *> | metric=<name> | max|min=<threshold> | <rule>. Playbook: <action>`

## Digital
- STD-WEB-01 | touchpoint=web_booking | metric=error_rate | max=1.0 | Booking transaction error rate must stay at or below 1 percent. Playbook: roll back the latest release, enable the waiting room, post a status banner.
- STD-WEB-02 | touchpoint=web_booking | metric=p95_latency_ms | max=2500 | Booking p95 latency must stay at or below 2500 ms. Playbook: scale out the search tier, serve cached fares, shed non-critical third-party scripts.
- STD-CHK-01 | touchpoint=checkin_app | metric=error_rate | max=1.0 | Mobile check-in error rate must stay at or below 1 percent. Playbook: fail over to the web check-in flow, page the app on-call, push a delay-free kiosk notice.
- STD-CHK-02 | touchpoint=checkin_app | metric=p95_latency_ms | max=2000 | Mobile check-in p95 latency must stay at or below 2000 ms. Playbook: scale the check-in API, disable the seat-map upsell, warm the cache.

## Physical
- STD-BAG-01 | touchpoint=airport_bagdrop | metric=queue_minutes | max=12 | Bag-drop wait must stay at or below 12 minutes. Playbook: open overflow desks, redirect travellers to kiosks, deploy floor staff with tablets.
- STD-SEC-01 | touchpoint=security | metric=queue_minutes | max=15 | Security queue must stay at or below 15 minutes. Playbook: open extra lanes, activate fast-track for tight connections, brief the airline on late-boarding risk.
- STD-FLT-01 | touchpoint=flight | metric=delay_minutes | max=30 | Departure delay must stay at or below 30 minutes. Playbook: proactively rebook tight connections, notify onward transfers, issue meal vouchers beyond 60 minutes.
- STD-IMM-01 | touchpoint=immigration | metric=queue_minutes | max=25 | Arrival immigration wait must stay at or below 25 minutes. Playbook: open all e-gates, request additional officers, pre-alert transfer and hotel partners.
- STD-TRF-01 | touchpoint=transfer | metric=wait_minutes | max=15 | Ground transfer wait must stay at or below 15 minutes. Playbook: dispatch standby vehicles, re-time the driver with live flight data, message the traveller with a pickup point.
- STD-HOT-01 | touchpoint=hotel_checkin | metric=queue_minutes | max=10 | Hotel check-in wait must stay at or below 10 minutes. Playbook: open a second desk, offer mobile key and express check-in, prepare welcome refreshments.
- STD-EXP-01 | touchpoint=experience | metric=queue_minutes | max=20 | Attraction entry wait must stay at or below 20 minutes. Playbook: release extra timed slots, open the second entrance, notify the guide to re-sequence the tour.

## Cross-cutting
- STD-SEN-01 | touchpoint=* | metric=sentiment | min=-0.2 | Rolling traveller sentiment must stay at or above -0.2. Playbook: send a service-recovery message, route complaints to a human agent, flag the touchpoint owner.

## Journey notes
Delays propagate downstream. A late departure shortens connection windows, lengthens arrival queues, and strands drivers and hotel desks. Treat the earliest degraded touchpoint in a connected run as the probable origin and confirm with a second reading before escalating.
Digital outages shift load to physical channels. When the check-in app degrades, expect the bag-drop desk queue to rise within minutes.
