# Milestone 1 review sample

20 documents across 8 categories.

Verify each item against its Federal Register page (html_url). Check: is the displayed comment deadline the earliest upcoming general comment date? Are reply/paperwork deadlines excluded? Are conflicts flagged correctly?

## deadline-conflict

### 2026-26380 — Promoting Technological Solutions To Combat Contraband Wireless Device Use in Co

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26380/promoting-technological-solutions-to-combat-contraband-wireless-device-use-in-correctional
- type: Proposed Rule  action: Proposed rule.
- published: 2026-12-28
- dates text: Interested parties may file comments on or before February 26, 2027; and reply comments on or before March 29, 2027. Written comments on the Initial Regulatory Flexibility Analysis (IRFA) in this document must have a separate and distinct heading designating them as responses to the IRFA and must be submitted on or before January 27, 2027.
- api comments_close_on: 2027-03-29
- api effective_on: 2027-02-26
- **displayed deadline: 2027-02-26** (conflict)
- displayed effective: None
- evidence: text gives 2027-02-26 ("Interested parties may file comments on or before February 26, 2027;") but comments_close_on is 2027-03-29
- flag: **deadline-conflict** — text gives 2027-02-26 ("Interested parties may file comments on or before February 26, 2027;") but comments_close_on is 2027-03-29
- date mentions: 2027-01-27 (paperwork), 2027-02-26 (comment), 2027-03-29 (reply)

### 2026-25072 — Television Broadcasting Services Knoxville, Tennessee

- url: https://www.federalregister.gov/documents/2026/12/10/2026-25072/television-broadcasting-services-knoxville-tennessee
- type: Proposed Rule  action: Proposed rule.
- published: 2026-12-10
- dates text: Comments must be filed on or before January 11, 2027 and reply comments on or before January 25, 2027.
- api comments_close_on: 2027-01-25
- api effective_on: 2027-01-11
- **displayed deadline: 2027-01-11** (conflict)
- displayed effective: None
- evidence: text gives 2027-01-11 ("Comments must be filed on or before January 11, 2027 and reply comments on or before January 25, 2027.") but comments_close_on is 2027-01-25
- flag: **deadline-conflict** — text gives 2027-01-11 ("Comments must be filed on or before January 11, 2027 and reply comments on or before January 25, 2027.") but comments_close_on is 2027-01-25
- date mentions: 2027-01-11 (comment), 2027-01-25 (reply)

### 2026-25064 — Satellite Spectrum Abundance; Spectrum Abundance for Weird Space Stuff

- url: https://www.federalregister.gov/documents/2026/12/10/2026-25064/satellite-spectrum-abundance-spectrum-abundance-for-weird-space-stuff
- type: Proposed Rule  action: Proposed rule.
- published: 2026-12-10
- dates text: Comments are due on or before January 11, 2027, and reply comments are due on or before February 8, 2027.
- api comments_close_on: 2027-02-08
- api effective_on: 2027-01-11
- **displayed deadline: 2027-01-11** (conflict)
- displayed effective: None
- evidence: text gives 2027-01-11 ("Comments are due on or before January 11, 2027, and reply comments are due on or before February 8, 2027.") but comments_close_on is 2027-02-08
- flag: **deadline-conflict** — text gives 2027-01-11 ("Comments are due on or before January 11, 2027, and reply comments are due on or before February 8, 2027.") but comments_close_on is 2027-02-08
- date mentions: 2027-01-11 (comment), 2027-02-08 (reply)

### 2026-23812 — Cybersecurity Labeling for Internet of Things

- url: https://www.federalregister.gov/documents/2026/11/23/2026-23812/cybersecurity-labeling-for-internet-of-things
- type: Proposed Rule  action: Proposed rule.
- published: 2026-11-23
- dates text: Comments are due on or before December 23, 2026; reply comments are due on or before January 7, 2027.
- api comments_close_on: 2027-01-07
- api effective_on: 2026-12-23
- **displayed deadline: 2026-12-23** (conflict)
- displayed effective: None
- evidence: text gives 2026-12-23 ("Comments are due on or before December 23, 2026;") but comments_close_on is 2027-01-07
- flag: **deadline-conflict** — text gives 2026-12-23 ("Comments are due on or before December 23, 2026;") but comments_close_on is 2027-01-07
- date mentions: 2026-12-23 (comment), 2027-01-07 (reply)

## wrong-year / unresolved

### 2026-25869 — Pipeline Safety: Repair Criteria for Hazardous Liquid and Gas Transmission Pipel

- url: https://www.federalregister.gov/documents/2026/12/21/2026-25869/pipeline-safety-repair-criteria-for-hazardous-liquid-and-gas-transmission-pipelines
- type: Proposed Rule  action: Notice of advisory committee meetings; extension of comment period.
- published: 2026-12-21
- dates text: The closing date for filing comments on the public advisory committee meetings is January 4, 2026.
- api comments_close_on: None
- api effective_on: None
- **displayed deadline: None** (unresolved)
- displayed effective: None
- evidence: comment date 2026-01-04 predates publication 2026-12-21: "The closing date for filing comments on the public advisory committee meetings is January 4, 2026."
- flag: **wrong-year-suspected** — comment date 2026-01-04 predates publication 2026-12-21: "The closing date for filing comments on the public advisory committee meetings is January 4, 2026."
- date mentions: 2026-01-04 (comment)

### 2026-22859 — Information Reporting Regarding Qualified Opportunity Zones and Updated Qualifie

- url: https://www.federalregister.gov/documents/2026/11/10/2026-22859/information-reporting-regarding-qualified-opportunity-zones-and-updated-qualified-opportunity-fund
- type: Proposed Rule  action: Notice of proposed rulemaking and notice of public hearing; correction.
- published: 2026-11-10
- dates text: The deadline for submitting written or electronic comments on the proposed rule was October 26, 2026.
- api comments_close_on: 2026-10-26
- api effective_on: None
- **displayed deadline: None** (unresolved)
- displayed effective: None
- evidence: comment date 2026-10-26 predates publication 2026-11-10: "The deadline for submitting written or electronic comments on the proposed rule was October 26, 2026."
- flag: **correction** — correction_of=None corrections=[]
- flag: **wrong-year-suspected** — comment date 2026-10-26 predates publication 2026-11-10: "The deadline for submitting written or electronic comments on the proposed rule was October 26, 2026."
- date mentions: 2026-10-26 (comment)

## api-only deadline

### 2026-26327 — Petition for Rulemaking To Consider Amendments to Regulations Governing Interim 

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26327/petition-for-rulemaking-to-consider-amendments-to-regulations-governing-interim-use-of-rights-of-way
- type: Proposed Rule  action: Proposed rule; extension of comment period.
- published: 2026-12-28
- dates text: The comment and reply comment periods established by the document published on November 25, 2026, at 91 FR 76174, are extended to February 8, 2027, and March 10, 2027, respectively.
- api comments_close_on: 2027-03-10
- api effective_on: None
- **displayed deadline: None** (api-only)
- displayed effective: None
- evidence: comments_close_on is 2027-03-10 but no comment date found in dates text
- flag: **unverified-api-deadline** — comments_close_on is 2027-03-10 but no comment date found in dates text
- date mentions: 2026-11-25 (reference), 2027-02-08 (reference), 2027-03-10 (reference)

### 2026-26079 — Solicitation of Proposals for New and Modified Safe Harbors and Special Fraud Al

- url: https://www.federalregister.gov/documents/2026/12/22/2026-26079/solicitation-of-proposals-for-new-and-modified-safe-harbors-and-special-fraud-alerts
- type: Proposed Rule  action: Notification of intent to develop regulations.
- published: 2026-12-22
- dates text: To ensure consideration, public comments must be received no later than 5 p.m. on February 22, 2027.
- api comments_close_on: 2027-02-22
- api effective_on: None
- **displayed deadline: None** (api-only)
- displayed effective: None
- evidence: comments_close_on is 2027-02-22 but no comment date found in dates text
- flag: **unverified-api-deadline** — comments_close_on is 2027-02-22 but no comment date found in dates text
- date mentions: 2027-02-22 (other)

### 2026-26072 — Reexport Retransfer Exemption and General Licenses

- url: https://www.federalregister.gov/documents/2026/12/22/2026-26072/reexport-retransfer-exemption-and-general-licenses
- type: Rule  action: Interim final rule; request for comments.
- published: 2026-12-22
- dates text: Effective date: The rule is effective on February 22, 2027.
- api comments_close_on: 2027-02-05
- api effective_on: 2027-02-22
- **displayed deadline: None** (api-only)
- displayed effective: 2027-02-22
- evidence: comments_close_on is 2027-02-05 but no comment date found in dates text
- flag: **unverified-api-deadline** — comments_close_on is 2027-02-05 but no comment date found in dates text
- date mentions: 2027-02-22 (effective)

## text-only deadline

### 2026-26133 — Extension of Tolerances for Emergency Exemptions; Multiple Chemicals

- url: https://www.federalregister.gov/documents/2026/12/23/2026-26133/extension-of-tolerances-for-emergency-exemptions-multiple-chemicals
- type: Rule  action: Final rule.
- published: 2026-12-23
- dates text: This rule is effective December 23, 2026. Objections and requests for hearings must be received on or before February 22, 2027 and must be filed in accordance with the instructions provided in 40 CFR part 178 (see also Unit I.C. of the SUPPLEMENTARY INFORMATION).
- api comments_close_on: None
- api effective_on: 2026-12-23
- **displayed deadline: 2027-02-22** (text-only)
- displayed effective: 2026-12-23
- evidence: Objections and requests for hearings must be received on or before February 22, 2027 and must be filed in accordance with the instructions provided in 40 CFR part 178 (see also Unit I.C.
- date mentions: 2026-12-23 (effective), 2027-02-22 (comment)

### 2026-26055 — Revocation of Food Standards for Milk and Cream, Cheeses and Related Cheese Prod

- url: https://www.federalregister.gov/documents/2026/12/22/2026-26055/revocation-of-food-standards-for-milk-and-cream-cheeses-and-related-cheese-products-and-frozen
- type: Rule  action: Final amendment; rule.
- published: 2026-12-22
- dates text: This rule is effective February 22, 2027. See section X for further information on the filing of objections. Either electronic or written objections and requests for a hearing on the final rule must be submitted by January 21, 2027.
- api comments_close_on: None
- api effective_on: 2027-02-22
- **displayed deadline: 2027-01-21** (text-only)
- displayed effective: 2027-02-22
- evidence: Either electronic or written objections and requests for a hearing on the final rule must be submitted by January 21, 2027.
- date mentions: 2027-01-21 (comment), 2027-02-22 (effective)

## confirmed deadline

### 2026-26365 — Standardizing Requesting and Scheduling Hearings Before an Administrative Law Ju

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26365/standardizing-requesting-and-scheduling-hearings-before-an-administrative-law-judge
- type: Proposed Rule  action: Notice of proposed rulemaking.
- published: 2026-12-28
- dates text: To ensure that your comments are considered, we must receive them no later than February 26, 2027.
- api comments_close_on: 2027-02-26
- api effective_on: None
- **displayed deadline: 2027-02-26** (confirmed)
- displayed effective: None
- evidence: To ensure that your comments are considered, we must receive them no later than February 26, 2027.
- date mentions: 2027-02-26 (comment)

### 2026-26297 — Magnuson-Stevens Act Provisions; Fisheries of the Northeastern United States; 20

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26297/magnuson-stevens-act-provisions-fisheries-of-the-northeastern-united-states-2027-2031-atlantic
- type: Rule  action: Interim final rule; request for comments.
- published: 2026-12-28
- dates text: Effective December 28, 2026. Public comments must be received by January 12, 2027.
- api comments_close_on: 2027-01-12
- api effective_on: 2026-12-28
- **displayed deadline: 2027-01-12** (confirmed)
- displayed effective: 2026-12-28
- evidence: Public comments must be received by January 12, 2027.
- date mentions: 2026-12-28 (effective), 2027-01-12 (comment)

### 2026-26294 — Additional Controlled Negative Pressure REDON Fit Testing Protocol: Respiratory 

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26294/additional-controlled-negative-pressure-redon-fit-testing-protocol-respiratory-protection-standard
- type: Proposed Rule  action: Proposed rule; request for comments.
- published: 2026-12-28
- dates text: Comments on this NPRM and other information must be submitted by February 26, 2027.
- api comments_close_on: 2027-02-26
- api effective_on: None
- **displayed deadline: 2027-02-26** (confirmed)
- displayed effective: None
- evidence: Comments on this NPRM and other information must be submitted by February 26, 2027.
- date mentions: 2027-02-26 (comment)

### 2026-26242 — Off-Highway Vehicles

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26242/off-highway-vehicles
- type: Proposed Rule  action: Proposed rule.
- published: 2026-12-28
- dates text: Send your comments on this proposed rule to the BLM on or before February 26, 2027. The BLM is not obligated to consider any comments received after this date in making their decisions on the final rule.
- api comments_close_on: 2027-02-26
- api effective_on: None
- **displayed deadline: 2027-02-26** (confirmed)
- displayed effective: None
- evidence: Send your comments on this proposed rule to the BLM on or before February 26, 2027.
- date mentions: 2027-02-26 (comment)

## withdrawal

### 2026-26356 — Procurement, Management, and Administration of Engineering and Design Related Se

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26356/procurement-management-and-administration-of-engineering-and-design-related-services-withdrawal
- type: Proposed Rule  action: Notice of proposed rulemaking; withdrawal.
- published: 2026-12-28
- dates text: The NPRM, "Procurement, Management, and Administration of Engineering and Design Related Services," Regulation Identifier Number (RIN) 2125-AG12, published on January 30, 2024 (89 FR 5819), is withdrawn as of December 28, 2026.
- api comments_close_on: None
- api effective_on: None
- **displayed deadline: None** (none)
- displayed effective: None
- flag: **withdrawal** — action='Notice of proposed rulemaking; withdrawal.' title='Procurement, Management, and Administration of Engineering and Design Related Services; Withdrawal'
- date mentions: 2024-01-30 (reference), 2026-12-28 (reference)

### 2026-25691 — Nevada: Codification and Incorporation by Reference of Approved Underground Stor

- url: https://www.federalregister.gov/documents/2026/12/17/2026-25691/nevada-codification-and-incorporation-by-reference-of-approved-underground-storage-tank-program
- type: Rule  action: Withdrawal of direct final rule.
- published: 2026-12-17
- dates text: Effective December 17, 2026, the EPA withdraws the direct final rule published at 91 FR 66652, on October 22, 2026.
- api comments_close_on: None
- api effective_on: 2026-12-17
- **displayed deadline: None** (none)
- displayed effective: 2026-12-17
- flag: **withdrawal** — action='Withdrawal of direct final rule.' title='Nevada: Codification and Incorporation by Reference of Approved Underground Storage Tank Program; Withdrawal'
- date mentions: 2026-10-22 (reference), 2026-12-17 (effective)

## correction

### 2026-26357 — 1675 MHz and 2020 MHz Auction (1675-1695 MHz and 2020-2025 MHz) FNPRM; Correctio

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26357/1675-mhz-and-2020-mhz-auction-1675-1695-mhz-and-2020-2025-mhz-fnprm-correction
- type: Proposed Rule  action: Proposed rule; correction.
- published: 2026-12-28
- dates text: The correction takes effect on December 28, 2026.
- api comments_close_on: None
- api effective_on: 2026-12-28
- **displayed deadline: None** (none)
- displayed effective: None
- flag: **correction** — correction_of=None corrections=[]
- date mentions: 2026-12-28 (other)

### 2026-26347 — Establishment of Class E Airspace; Peoria, IL

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26347/establishment-of-class-e-airspace-peoria-il
- type: Rule  action: Final rule; correction.
- published: 2026-12-28
- dates text: The effective date of the final rule published in the Federal Register on October 6, 2026, remains 0901 UTC, December 24, 2026. The Director of the Federal Register approves this incorporation by reference action under 1 CFR part 51, subject to the annual revision of FAA Order JO 7400.11 and publication of conforming amendments.
- api comments_close_on: None
- api effective_on: 2026-10-06
- **displayed deadline: None** (none)
- displayed effective: 2026-10-06
- flag: **correction** — correction_of=None corrections=[]
- date mentions: 2026-10-06 (reference), 2026-12-24 (reference)

## no dates

### 2026-26356 — Procurement, Management, and Administration of Engineering and Design Related Se

- url: https://www.federalregister.gov/documents/2026/12/28/2026-26356/procurement-management-and-administration-of-engineering-and-design-related-services-withdrawal
- type: Proposed Rule  action: Notice of proposed rulemaking; withdrawal.
- published: 2026-12-28
- dates text: The NPRM, "Procurement, Management, and Administration of Engineering and Design Related Services," Regulation Identifier Number (RIN) 2125-AG12, published on January 30, 2024 (89 FR 5819), is withdrawn as of December 28, 2026.
- api comments_close_on: None
- api effective_on: None
- **displayed deadline: None** (none)
- displayed effective: None
- flag: **withdrawal** — action='Notice of proposed rulemaking; withdrawal.' title='Procurement, Management, and Administration of Engineering and Design Related Services; Withdrawal'
- date mentions: 2024-01-30 (reference), 2026-12-28 (reference)
