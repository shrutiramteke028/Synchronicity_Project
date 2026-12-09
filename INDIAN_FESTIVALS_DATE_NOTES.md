# Indian Festival Dataset: Sources and Annual Updates

The annual event records are in [`backend/data/indian_festivals.json`](backend/data/indian_festivals.json). The Positional Astronomy Centre's Rashtriya Panchang, published by the India Meteorological Department, is the primary source for calendric and principal festival dates. The Department of Personnel and Training's Central Government holiday notification is a secondary official source. Records retain source links, category, greeting, date and verification state.

The app uses `Asia/Kolkata` for the observance-day boundary. The Home banner endpoint and FCM scheduler both consume the same server-side dataset. Only records with `date_status: "verified"` are returned or scheduled. Moon-sighting-dependent events are explicitly marked `pending_moon_sighting` until an official announcement is available; their tentative date is not shown or notified. The existing per-recipient notification ledger continues to prevent duplicates and retry failures.

## Sources consulted

- IMD Rashtriya Panchang overview: [Rashtriya Panchang, India Meteorological Department](https://mausam.imd.gov.in/responsive/rashtriyPanchang.php). IMD describes the Panchang as a Positional Astronomy Centre publication with a yearly calendric table and principal festivals and anniversaries.
- IMD annual principal-festivals table: [Principal Festivals & Anniversaries, Rashtriya Panchang](https://packolkata.imd.gov.in/panchang/ur/festivals). The official table consulted covers 2026 into April 2027 and provides dates for observances including Holi, Ram Navami, Mahavir Jayanti and Maha Shivratri.
- Secondary source: [DoPT Holidays for 2027, Government of India](https://documents.doptcirculars.nic.in/D2/D02est/Holiday%20list%202027Cj0HU.PDF). This notice provides official dates for 2027 holidays and says Id-ul-Fitr, Id-ul-Zuha, Muharram and Id-e-Milad may change depending on moon sighting.
- Secondary source: [DoPT Holidays for 2026, Government of India](https://documents.doptcirculars.nic.in/D2/D02est/Holidays%20to%20be%20observed%20in%20Central%20Government%20Offices%20during%20the%20year%2020265vgBs.pdf). This notice provides 2026 dates and the same moon-sighting caveat for specified Islamic holidays.
- Recurring national observances: [List of National and Special Days, Ministry of Home Affairs](https://www.mha.gov.in/files/policies_guidelines_document/dayslist.pdf). This official list gives the recurring dates for National Science Day, Constitution Day, and Children's Day, preserving the existing greetings for those days.
- Official notification index: [DoPT Orders and Notifications](https://doptcirculars.nic.in/Default.aspx?URL=dFaVfDsok83H).

## Verified 2027 records

The dataset currently verifies Makar Sankranti, Pongal, Republic Day, Maha Shivratri, Holi, Ram Navami, Mahavir Jayanti, Buddha Purnima, Independence Day, Raksha Bandhan, Janmashtami, Ganesh Chaturthi, Onam, Gandhi Jayanti, Dussehra, Diwali, Bhai Dooj, Guru Nanak Jayanti, Christmas, National Science Day, Children's Day, and Constitution Day against the official source material linked on each record. The annual Central Government notification marks Eid al-Fitr and Eid al-Adha dates as subject to moon sighting. Their 2027 records are retained for review but remain `pending_moon_sighting` and are excluded from both banners and notifications.

## Updating another year

1. Obtain the new year's Rashtriya Panchang from IMD/PAC and the applicable annual DoPT notification. Use the IMD Panchang as the primary calendric reference and DoPT as a secondary official confirmation or where the relevant year's Panchang entry is not yet published.
2. Add a year array to `backend/data/indian_festivals.json`. Give each record a stable `key`, `name`, ISO Gregorian `date`, `category`, `greeting`, `date_status`, and `sources`. Use the official Indian observance date in `Asia/Kolkata`.
3. Do not copy lunar dates from a previous year. Keep any tentative crescent-based date `pending_moon_sighting`; use `verified` only after authoritative annual confirmation. The event is automatically suppressed until marked verified and the date is corrected.
4. No Flutter code, paid API, database migration or frontend rebuild is required to update dates. The backend reads the JSON file as it serves and schedules events. Deploy the updated dataset with the backend; review the source link and validation tests.

Adding a newly verified date to the JSON makes it available to the existing banner endpoint and FCM scheduler. FCM credentials and the existing application notification setup are still required for actual push delivery.
