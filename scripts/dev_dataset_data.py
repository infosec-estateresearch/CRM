"""CRM-DATA-001: the invented data behind scripts/seed_dev_dataset.py (standard library only; development only).

Everything here is made up. The firms, people, deceased persons, case numbers and addresses are invented; any likeness to a
real firm or person is chance. Telephone numbers are in the ranges Ofcom reserves for drama use (so none can ring a real
line), e-mail addresses use the reserved example.test domain, and websites use it too. Streets are invented; the towns and
the shape of the postcodes are real so that the screens look as they will in use.

The data is plain tables, written out in full, so a reader can see exactly what the Product Owner will see. Only the
enquiries' dates are computed (relative to the day of loading), so that open enquiries are always in the future and
closed ones in the past.
"""

# ----------------------------------------------------------------------------------------------------------------
# Staff: named people, the owners of firms, enquiries and activities. Provisioned by scripts/provision_users.py
# (see `seed_dev_dataset.py --print-staff-json`); sfId values are development-only and match no Salesforce user.
# ----------------------------------------------------------------------------------------------------------------
STAFF_DOMAIN = "estate-research.example.test"
STAFF = [
    # key, first, last, job title, teams
    ("eleanor", "Eleanor", "Fairweather", "Research Director", ["Enquiries", "Firm management"]),
    ("priya", "Priya", "Raman", "Head of Client Services", ["Enquiries"]),
    ("daniel", "Daniel", "Okafor", "Senior Genealogist", ["Enquiries"]),
    ("hannah", "Hannah", "Whitcombe", "Business Development Manager", ["Firm management"]),
    ("marcus", "Marcus", "Lindqvist", "Genealogist", ["Enquiries"]),
    ("aisha", "Aisha", "Rahman", "Client Liaison Officer", ["Enquiries", "Firm management"]),
    ("tom", "Tom", "Brennan", "Ancillary Services Officer", ["Ancillary intake"]),
]
ROLE = "ER User"

# ----------------------------------------------------------------------------------------------------------------
# Service types (the reference list the enquiry form offers).
# ----------------------------------------------------------------------------------------------------------------
SERVICE_TYPES = [
    # name, typical quoted fee range (GBP)
    ("Heir tracing - intestacy", (3500, 14000)),
    ("Missing beneficiary tracing", (1800, 7500)),
    ("Family tree and pedigree report", (950, 3200)),
    ("Statutory declaration support", (600, 1800)),
    ("Will and codicil search", (450, 950)),
    ("Overseas assets research", (2400, 9800)),
    ("Share sale research", (1500, 5200)),
    ("Legal rights check", (700, 2100)),
    ("Unclaimed estate investigation", (2800, 11500)),
    ("Beneficiary verification and identity checks", (800, 2600)),
]

# ----------------------------------------------------------------------------------------------------------------
# Firm groups and firms. tier is the firm's Tier field ("type" in the data model). Branches name their head office.
# phone: the area key into PHONE_PREFIX. pms: practice management system the firm uses (invented product names).
# ----------------------------------------------------------------------------------------------------------------
PHONE_PREFIX = {
    # key: (E.164 prefix, first number of the Ofcom drama block used). Each block holds 1,000 numbers.
    "london": "+442079460",
    "leeds": "+441134960",
    "manchester": "+441614960",
    "birmingham": "+441214960",
    "bristol": "+441174960",
    "sheffield": "+441144960",
    "nottingham": "+441154960",
    "leicester": "+441164960",
    "cardiff": "+442920180",
    "belfast": "+442896496",
    "edinburgh": "+441314960",
    "glasgow": "+441414960",
    "liverpool": "+441514960",
    "newcastle": "+441914980",
    "other": "+441632960",
}

GROUPS = [
    ("Pemberton Legal Group", "A national private-client practice with four offices."),
    ("Harcourt Marsh Partnership", "Midlands solicitors' partnership; offices share a probate team."),
    ("Northgate Law Network", "North-East network of firms trading under one brand."),
    ("Calder & Vale Group", "Yorkshire and East Midlands practice."),
    ("Westbourne Probate Alliance", "Referral alliance of independent South-West probate firms (separate legal entities)."),
    ("Lochside Legal Group", "Scottish practice with offices in Glasgow and Edinburgh."),
]

# name, group (or None), parent (or None), industry, tier, area key, street, city, postcode, pms, learning access, account manager key
FIRMS = [
    # --- Pemberton Legal Group
    ("Pemberton Legal LLP", "Pemberton Legal Group", None, "Solicitor", "Tier 1", "london", "41 Marlow Court, Chancery Row", "London", "EC4A 3BQ", "MatterPoint", "Full Access", "hannah"),
    ("Pemberton Legal LLP - Leeds", "Pemberton Legal Group", "Pemberton Legal LLP", "Solicitor", "Tier 1", "leeds", "9 Wharfside Square", "Leeds", "LS1 4HR", "MatterPoint", "Full Access", "hannah"),
    ("Pemberton Legal LLP - Manchester", "Pemberton Legal Group", "Pemberton Legal LLP", "Solicitor", "Tier 1", "manchester", "22 Cheetham Gate", "Manchester", "M3 5JW", "MatterPoint", "TLP", "hannah"),
    ("Pemberton Legal LLP - Bristol", "Pemberton Legal Group", "Pemberton Legal LLP", "Solicitor", "Tier 2", "bristol", "6 Redcliffe Terrace", "Bristol", "BS1 6QX", "MatterPoint", "TLP", "aisha"),
    # --- Harcourt Marsh Partnership
    ("Harcourt Marsh Solicitors", "Harcourt Marsh Partnership", None, "Solicitor", "Tier 1", "birmingham", "75 Colmore Mews", "Birmingham", "B3 2AX", "CaseLine", "Full Access", "hannah"),
    ("Harcourt Marsh Solicitors - Coventry", "Harcourt Marsh Partnership", "Harcourt Marsh Solicitors", "Solicitor", "Tier 2", "other", "14 Spon Lane", "Coventry", "CV1 3DP", "CaseLine", "TLP", "aisha"),
    ("Harcourt Marsh Solicitors - Wolverhampton", "Harcourt Marsh Partnership", "Harcourt Marsh Solicitors", "Solicitor", "Tier 3", "other", "3 Darlington Yard", "Wolverhampton", "WV1 4EB", "CaseLine", "No", "aisha"),
    # --- Northgate Law Network
    ("Northgate Law Ltd", "Northgate Law Network", None, "Solicitor", "Tier 2", "newcastle", "18 Collingwood Quay", "Newcastle upon Tyne", "NE1 3DX", "LegalDesk", "TLP", "priya"),
    ("Northgate Law - Durham", "Northgate Law Network", "Northgate Law Ltd", "Solicitor", "Tier 3", "other", "5 Elvet Bridge Row", "Durham", "DH1 3AG", "LegalDesk", "No", "priya"),
    ("Northgate Law - Sunderland", "Northgate Law Network", "Northgate Law Ltd", "Solicitor", "Tier 3", "other", "27 Fawcett Street West", "Sunderland", "SR1 1RH", "LegalDesk", "No", "priya"),
    ("Northgate Law - York", "Northgate Law Network", "Northgate Law Ltd", "Solicitor", "Tier 2", "other", "11 Micklegate Passage", "York", "YO1 6JX", "LegalDesk", "E-Course", "priya"),
    # --- Calder & Vale Group
    ("Calder & Vale LLP", "Calder & Vale Group", None, "Solicitor", "Tier 2", "sheffield", "33 Norfolk Arcade", "Sheffield", "S1 2JA", "CaseLine", "TLP", "aisha"),
    ("Calder & Vale LLP - Nottingham", "Calder & Vale Group", "Calder & Vale LLP", "Solicitor", "Tier 3", "nottingham", "8 Weekday Cross", "Nottingham", "NG1 2GB", "CaseLine", "No", "aisha"),
    ("Calder & Vale LLP - Leicester", "Calder & Vale Group", "Calder & Vale LLP", "Solicitor", "Tier 3", "leicester", "21 Granby Lane", "Leicester", "LE1 6FB", "CaseLine", "No", "aisha"),
    # --- Westbourne Probate Alliance (independent firms in one group; no head office)
    ("Westbourne Probate Ltd", "Westbourne Probate Alliance", None, "Other Legal Service", "Tier 2", "other", "2 Southernhay Walk", "Exeter", "EX1 1UE", "MatterPoint", "TLP", "hannah"),
    ("Tavistock Estates Solicitors", "Westbourne Probate Alliance", None, "Solicitor", "Tier 3", "other", "16 Bedford Terrace", "Plymouth", "PL1 2EQ", "LegalDesk", "No", "priya"),
    ("Fenwick & Strand Solicitors", "Westbourne Probate Alliance", None, "Solicitor", "Tier 3", "other", "4 Lemon Quay Lane", "Truro", "TR1 2LW", "CaseLine", "E-Course", "priya"),
    # --- Lochside Legal Group
    ("Lochside Legal LLP", "Lochside Legal Group", None, "Solicitor", "Tier 2", "glasgow", "88 Bothwell Close", "Glasgow", "G2 4JR", "MatterPoint", "TLP", "marcus"),
    ("Lochside Legal LLP - Edinburgh", "Lochside Legal Group", "Lochside Legal LLP", "Solicitor", "Tier 2", "edinburgh", "12 Rutland Wynd", "Edinburgh", "EH2 4AA", "MatterPoint", "TLP", "marcus"),
    # --- Independent firms
    ("Ashdown Rowe Solicitors", None, None, "Solicitor", "Tier 1", "other", "19 Regency Mews", "Brighton", "BN1 2FN", "MatterPoint", "Full Access", "hannah"),
    ("Kestrel & Lyle Solicitors", None, None, "Solicitor", "Tier 3", "other", "7 Tombland Alley", "Norwich", "NR3 1HF", "LegalDesk", "No", "priya"),
    ("Brambleby Solicitors", None, None, "Solicitor", "Tier 2", "other", "30 Trumpington Close", "Cambridge", "CB2 1QY", "CaseLine", "TLP", "aisha"),
    ("Orchard Lane Law", None, None, "Solicitor", "Tier 3", "other", "10 Cowley Orchard", "Oxford", "OX4 1AB", "LegalDesk", "No", "daniel"),
    ("Hartwell Finch LLP", None, None, "Solicitor", "Tier 2", "cardiff", "5 Windsor Gate", "Cardiff", "CF10 3AX", "MatterPoint", "TLP", "marcus"),
    ("Penrose Ainsley Solicitors", None, None, "Solicitor", "Tier 4", "other", "26 Kingsway Passage", "Swansea", "SA1 3LP", "CaseLine", "No", "marcus"),
    ("Mulholland & Reid", None, None, "Solicitor", "Tier 3", "belfast", "14 Victoria Lane", "Belfast", "BT1 4DJ", "LegalDesk", "No", "marcus"),
    ("Thackeray Dunn LLP", None, None, "Solicitor", "Tier 1", "liverpool", "52 Castle Wharf", "Liverpool", "L2 3PY", "MatterPoint", "Full Access", "hannah"),
    ("Alder Quay Law", None, None, "Solicitor", "Tier 4", "other", "3 Ocean Parade", "Southampton", "SO14 3TH", "CaseLine", "No", "daniel"),
    ("Ravensworth Legal", None, None, "Solicitor", "Tier 4", "other", "8 Land of Green Ginger", "Hull", "HU1 2EG", "LegalDesk", "No", "daniel"),
    ("Greywell Chambers", None, None, "Barrister", "Tier 3", "london", "2 Plowden Buildings", "London", "EC4Y 9AD", "", "No", "eleanor"),
    ("Stannard & Co Chartered Accountants", None, None, "Accountant", "Tier 4", "other", "17 Forbury Row", "Reading", "RG1 3EU", "", "No", "daniel"),
    ("Fitzgerald Maher Wills & Probate", None, None, "Other Legal Service", "Tier 3", "other", "6 Eastgate Row North", "Chester", "CH1 1LE", "LegalDesk", "TLP", "tom"),
    ("Linden Trustees Ltd", None, None, "Other", "Tier 4", "other", "1 Priory Walk", "Bedford", "MK40 1HD", "", "No", "tom"),
    ("Meridian Probate Services", None, None, "Other Legal Service", "Prospect", "other", "23 Station Parade", "Harrogate", "HG1 1TE", "", "No", "hannah"),
    ("Saltmarsh & Pike Solicitors", None, None, "Solicitor", "Closed/Ceased Trading", "other", "9 Buttermarket Close", "Ipswich", "IP1 1BT", "LegalDesk", "No", "priya"),
]

# ----------------------------------------------------------------------------------------------------------------
# Contacts. firm name -> list of (first, last, job title). The e-mail address is first.last at the firm's domain.
# A contact in the second list is also linked to a second firm (shown on both firms).
# ----------------------------------------------------------------------------------------------------------------
CONTACTS = {
    "Pemberton Legal LLP": [("Rosalind", "Ketteridge", "Partner, Private Client"), ("Callum", "Ashworth", "Senior Associate, Trusts and Estates"), ("Naomi", "Esiri", "Probate Executive")],
    "Pemberton Legal LLP - Leeds": [("Gareth", "Holroyd", "Head of Private Client"), ("Fiona", "Marchetti", "Probate Paralegal")],
    "Pemberton Legal LLP - Manchester": [("Imran", "Choudhury", "Partner"), ("Beth", "Aldous", "Trusts and Estates Manager")],
    "Pemberton Legal LLP - Bristol": [("Rhys", "Tregarthen", "Associate Solicitor")],
    "Harcourt Marsh Solicitors": [("Penelope", "Strand", "Senior Partner"), ("Anil", "Deshmukh", "Probate Manager"), ("Joanne", "Whitlock", "Estates Administrator")],
    "Harcourt Marsh Solicitors - Coventry": [("Simon", "Eades", "Partner")],
    "Harcourt Marsh Solicitors - Wolverhampton": [("Kerry", "Ludlow", "Probate Executive")],
    "Northgate Law Ltd": [("Alasdair", "Birtwistle", "Managing Partner"), ("Leanne", "Corcoran", "Head of Wills, Trusts and Probate")],
    "Northgate Law - Durham": [("Martin", "Hepple", "Solicitor")],
    "Northgate Law - Sunderland": [("Grace", "Oyelaran", "Probate Paralegal")],
    "Northgate Law - York": [("Toby", "Fairclough", "Partner"), ("Mei", "Sutcliffe", "Associate")],
    "Calder & Vale LLP": [("Victoria", "Hallam", "Partner, Private Client"), ("Dev", "Patel", "Senior Associate")],
    "Calder & Vale LLP - Nottingham": [("Carol", "Brigstock", "Probate Manager")],
    "Calder & Vale LLP - Leicester": [("Yusuf", "Mansoor", "Solicitor")],
    "Westbourne Probate Ltd": [("Harriet", "Penhale", "Director"), ("Neil", "Trevorrow", "Case Manager")],
    "Tavistock Estates Solicitors": [("Dorothy", "Quick", "Partner")],
    "Fenwick & Strand Solicitors": [("Lowenna", "Carne", "Solicitor")],
    "Lochside Legal LLP": [("Fraser", "MacAllister", "Partner"), ("Isla", "Drummond", "Senior Associate")],
    "Lochside Legal LLP - Edinburgh": [("Catriona", "Beattie", "Associate")],
    "Ashdown Rowe Solicitors": [("Julian", "Rowe", "Senior Partner"), ("Mariam", "Kone", "Head of Probate"), ("Lucy", "Pardoe", "Estates Paralegal")],
    "Kestrel & Lyle Solicitors": [("Bernard", "Lyle", "Partner")],
    "Brambleby Solicitors": [("Sophie", "Ainscough", "Partner"), ("Ravi", "Menon", "Associate Solicitor")],
    "Orchard Lane Law": [("Edmund", "Tull", "Principal")],
    "Hartwell Finch LLP": [("Sian", "Pritchard", "Partner"), ("Owen", "Gethin", "Probate Executive")],
    "Penrose Ainsley Solicitors": [("Cerys", "Ainsley", "Partner")],
    "Mulholland & Reid": [("Declan", "Reid", "Partner"), ("Aoife", "McCartan", "Solicitor")],
    "Thackeray Dunn LLP": [("Marguerite", "Dunn", "Partner, Contentious Probate"), ("Stuart", "Kenyon", "Associate"), ("Priscilla", "Obi", "Estates Manager")],
    "Alder Quay Law": [("Wendy", "Packham", "Solicitor")],
    "Ravensworth Legal": [("Colin", "Skerrett", "Partner")],
    "Greywell Chambers": [("Imogen", "Fairbairn", "Barrister, Chancery"), ("Julius", "Adeyemi", "Clerk")],
    "Stannard & Co Chartered Accountants": [("Roger", "Stannard", "Partner, Tax and Trusts")],
    "Fitzgerald Maher Wills & Probate": [("Brigid", "Maher", "Director"), ("Peter", "Fitzgerald", "Will Writer")],
    "Linden Trustees Ltd": [("Miriam", "Haslam", "Trust Officer")],
    "Meridian Probate Services": [("Dean", "Gorringe", "Owner")],
    "Saltmarsh & Pike Solicitors": [("Arthur", "Pike", "Former Partner")],
}
# ----------------------------------------------------------------------------------------------------------------
# Added for the reports (CRM-RPT-001): a second region (PE, beside NG) and firm-level presentations and bag drops, so
# every report has known answers. They are appended, never mixed into the main draw, so the earlier records keep their names.
# ----------------------------------------------------------------------------------------------------------------
EXTRA_FIRMS = [
    ("Fenland Probate Solicitors", None, None, "Solicitor", "Tier 2", "other", "14 Cathedral Square", "Peterborough", "PE1 1XS", "CaseLine", "TLP", "daniel"),
    ("Nene Valley Law", None, None, "Solicitor", "Tier 3", "other", "6 Priestgate Walk", "Peterborough", "PE1 1JD", "LegalDesk", "No", "marcus"),
    ("Welland Legal LLP", None, None, "Solicitor", "Tier 3", "other", "3 St Mary's Hill Yard", "Stamford", "PE9 2DP", "MatterPoint", "No", "hannah"),
]
EXTRA_FIRM_NAMES = {f[0] for f in EXTRA_FIRMS}
FIRMS = FIRMS + EXTRA_FIRMS
CONTACTS.update({
    "Fenland Probate Solicitors": [("Gillian", "Aspinall", "Partner"), ("Tariq", "Hussein", "Probate Manager")],
    "Nene Valley Law": [("Bryony", "Challis", "Principal Solicitor")],
    "Welland Legal LLP": [("Osian", "Treharne", "Partner"), ("Maeve", "Cullen", "Associate")],
})
# firm, stage, service type, quoted fee, close date as days from the day of loading, owner, postcode of the estate, deceased
EXTRA_ENQUIRIES = [
    ("Fenland Probate Solicitors", "Instructed", "Heir tracing - intestacy", 2850, -34, "daniel", "PE1 2", "Ivy Elizabeth Marchbanks"),
    ("Fenland Probate Solicitors", "Quoted", "Missing beneficiary tracing", 1900, 21, "daniel", "PE2 8", "Leonard Ernest Whitelock"),
    ("Nene Valley Law", "Enquiry", "Will and codicil search", None, 38, "marcus", "PE3 6", "Constance Rhoda Danby"),
    ("Nene Valley Law", "Lost", "Share sale research", 2400, -22, "marcus", "PE1 4", "Horace Victor Pellew"),
    ("Welland Legal LLP", "Instructed", "Unclaimed estate investigation", 7200, -60, "hannah", "PE9 1", "Muriel Jean Cattermole"),
    ("Welland Legal LLP", "Quoted", "Family tree and pedigree report", 1450, 12, "hannah", "PE9 2", "Eustace Gilbert Rudkin"),
    ("Calder & Vale LLP - Nottingham", "Quoted", "Beneficiary verification and identity checks", 1350, 16, "aisha", "NG2 3", "Dorcas Hilda Wragg"),
    ("Calder & Vale LLP - Nottingham", "Instructed", "Overseas assets research", 5400, -41, "aisha", "NG7 4", "Alfred Cuthbert Mansell"),
]
# Firm-level meetings: name, firm, meeting type, status, days from the day of loading, hour, owner, where
MEETING_EVENTS = [
    ("Lunch-and-learn: tracing missing beneficiaries", "Pemberton Legal LLP", "Presentation", "Held", -33, 12, "hannah", "Firm's London office"),
    ("Lunch-and-learn: tracing missing beneficiaries", "Pemberton Legal LLP - Leeds", "Presentation", "Held", -26, 12, "hannah", "Firm's Leeds office"),
    ("Presentation to the private client team", "Harcourt Marsh Solicitors", "Presentation", "Held", -48, 14, "aisha", "Firm's Birmingham office"),
    ("Webinar: unclaimed estates and the Bona Vacantia list", "Northgate Law Ltd", "Presentation", "Held", -12, 11, "priya", "Online"),
    ("Presentation: working with an estate research partner", "Calder & Vale LLP - Nottingham", "Presentation", "Planned", 2, 10, "aisha", "Firm's Nottingham office"),
    ("Lunch-and-learn: heir tracing basics", "Fenland Probate Solicitors", "Presentation", "Planned", 7, 12, "daniel", "Firm's Peterborough office"),
    ("Bag drop: information packs for the probate team", "Brambleby Solicitors", "Bag Drop", "Held", -19, 10, "marcus", "Firm's office"),
    ("Bag drop: new service leaflets", "Lochside Legal LLP", "Bag Drop", "Planned", 4, 10, "marcus", "Firm's office"),
    ("Introduction meeting with the new head of probate", "Harcourt Marsh Solicitors - Coventry", "Meeting", "Held", -9, 15, "hannah", "Firm's Coventry office"),
]

# These contacts are linked to a second firm as well (first, last of the contact -> second firm)
SECOND_FIRM = {
    ("Rosalind", "Ketteridge"): "Pemberton Legal LLP - Leeds",
    ("Victoria", "Hallam"): "Calder & Vale LLP - Nottingham",
    ("Julian", "Rowe"): "Greywell Chambers",
}

# ----------------------------------------------------------------------------------------------------------------
# Enquiries. The generator draws from these; everything is fixed by SEED so a re-run produces the same set.
# ----------------------------------------------------------------------------------------------------------------
SEED = 20261208

DECEASED_FIRST = ["Margaret", "Arthur", "Doris", "Frederick", "Winifred", "Harold", "Edna", "Stanley", "Beryl", "Cyril", "Phyllis",
                  "Reginald", "Joan", "Norman", "Vera", "Leonard", "Gladys", "Albert", "Irene", "Walter", "Marjorie", "Eric",
                  "Ethel", "Percy", "Sylvia", "Gordon", "Hilda", "Raymond", "Olive", "Kenneth", "Mavis", "Douglas", "Dorothy",
                  "Clifford", "Elsie", "Trevor", "Nora", "Bernard", "Lilian", "Maurice", "Pamela", "Ronald", "Brenda", "Victor"]
DECEASED_LAST = ["Hargreaves", "Tomlinson", "Wetherby", "Cartwright", "Pickering", "Dunmore", "Ellacott", "Brackenbury", "Haddow",
                 "Fenwick", "Garside", "Mortlock", "Sandiford", "Pettigrew", "Lowther", "Ashby", "Rawlinson", "Calloway",
                 "Whitehead", "Thorburn", "Gosling", "Aldred", "Penhallow", "Ormerod", "Bickerstaff", "Yeomans", "Carrick",
                 "Hollis", "Treloar", "Winterbourne", "Gadsby", "Marriott", "Quennell", "Stapleton", "Ridgway", "Kingsnorth",
                 "Pomfret", "Lacey", "Dunstan", "Eastwood", "Fothergill", "Gribble", "Heslop", "Iredale"]
MALE_FIRST = {"Arthur", "Frederick", "Harold", "Stanley", "Cyril", "Reginald", "Norman", "Leonard", "Albert", "Walter", "Eric", "Percy",
              "Gordon", "Raymond", "Kenneth", "Douglas", "Clifford", "Trevor", "Bernard", "Maurice", "Ronald", "Victor"}
MIDDLE_FEMALE = ["Mary", "Ann", "Rose", "Jane", "May", "Grace", "Alice", ""]
MIDDLE_MALE = ["William", "James", "Edward", "George", "Henry", "John", ""]
# deceased's last known postcode areas (outward code + sector only, so no full postcode points at a household)
DECEASED_POSTCODES = ["LS6 2", "M14 5", "B29 7", "BS7 8", "S11 8", "NG5 1", "LE2 3", "NE3 4", "DH1 2", "EX2 5", "PL4 6", "G12 0",
                      "EH9 1", "CF14 2", "BT9 6", "L18 1", "SO17 2", "HU6 7", "BN2 9", "NR2 3", "CB4 1", "OX2 6", "SA2 0", "CV3 5",
                      "YO24 1", "TR1 3", "IP4 2", "HG2 8", "CH2 3", "RG6 1", "MK41 7", "WV3 0", "SR2 7"]

KEY_INFORMATION = [
    "Intestate. No known spouse or children. Cousins on the maternal side believed living; the firm holds a short family history.",
    "Will names a nephew who emigrated in the 1980s. Last known address in Ontario; needs tracing and verification.",
    "Residuary estate to be divided between nine grandchildren, two of whom cannot be located by the executors.",
    "Intestacy. Two half-siblings from the father's second marriage. Parish records for the first marriage not yet seen.",
    "Estate of about three hundred thousand pounds. Possible claimant under the legal rights provisions; birth certificates required.",
    "Will refers to a godson by first name only. Executors have a school photograph and a 1962 address.",
    "Property held jointly with a brother who predeceased. Brother's line of descent needs establishing.",
    "Shares in a private company; the share register lists a former address for the deceased. Share sale pending.",
    "Deceased spent his working life abroad. Overseas bank account reported; documents are with the firm.",
    "Family tree needed for a statutory declaration. Three generations already confirmed from census returns.",
    "Elderly client, no close family. Firm acts as executor. Distant relatives named in a 1998 letter on the file.",
    "Gift over in the will to 'the children of my late cousin'. The cousin had at least four children by two marriages.",
    "Beneficiary has changed surname twice. Identity checks required before distribution.",
    "Charity named as residuary beneficiary has merged; the firm wants confirmation of the successor body.",
    "Unclaimed estate referred by the Treasury Solicitor's list. No will found; relatives to be established from scratch.",
]
DESCRIPTIONS = [
    "Telephone enquiry from the firm's probate team; written instructions to follow.",
    "Referred by the partner after a first meeting with the executors.",
    "Repeat instruction from a firm we have worked with before.",
    "Email enquiry. The firm asked for a fixed fee and an indication of timescale.",
    "Introduced at the regional probate forum; quote requested the same week.",
    "Executors are keen to distribute before the end of the financial year.",
]
LOSS_REASONS = ["No longer needed", "Lost to Competitor", "Price", "No Decision / Non-Responsive", "Solicitor carried out in house",
                "Unable to work in that country", "Lost to Lay Client", "Other"]
CATEGORIES = ["Yes", "Yes", "Yes", "No", "Ancillary", "Legal rights check", "Overseas Assets", "Share Sale"]

# stage -> number of enquiries; progressed through the stages in order so the history shows real moves
STAGE_COUNTS = [("Enquiry", 9), ("Quoted", 12), ("Instructed", 19), ("Lost", 8)]

TASK_NAMES = [
    "Send quote and terms of business", "Chase executors for signed instruction", "Request birth and marriage certificates",
    "Order census extracts", "Check electoral roll for last known address", "Draft family tree for the firm",
    "Call the firm about the missing beneficiary", "Prepare statutory declaration draft", "Verify identity documents received",
    "Review will and codicil copies", "Update the firm on progress", "Send final report and invoice",
]
CALL_NAMES = ["Call with the firm's probate team", "Follow-up call on the quote", "Call to the executor", "Progress call",
              "Call about identity checks"]
MEETING_NAMES = ["Meeting with the executors", "Case review", "Video call with the firm", "Briefing with the research team",
                 "Quote walkthrough"]
EMAIL_SUBJECTS = [
    "Re: {deceased} - instruction and terms", "{deceased} estate - documents attached", "Quote for {service}",
    "Re: {deceased} - update on the search", "{deceased}: family tree draft for comment",
]
