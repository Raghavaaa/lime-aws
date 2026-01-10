"""
Case Discussion Patterns and Constants - V4.2 TCRE
Domain patterns, side detection, drift blocklist, question intents, law points
"""

from typing import Dict, List, Tuple
from .models import Domain, Side, Layer, Posture, LawPoint


# =============================================================================
# DOMAIN DETECTION PATTERNS
# =============================================================================

DOMAIN_PATTERNS: Dict[Domain, List[str]] = {
    Domain.TRADEMARK: [
        r"trademark",
        r"trade\s*mark",
        r"brand\s*name",
        r"logo\s*infringement",
        r"passing\s*off",
        r"trade\s*marks?\s*act",
        r"registered\s*mark",
        r"unregistered\s*mark",
        r"prior\s*user",
        r"section\s*34",
        r"section\s*29",
        r"section\s*47",
    ],
    Domain.PROPERTY: [
        r"property",
        r"land",
        r"plot",
        r"title\s*deed",
        r"sale\s*deed",
        r"encumbrance",
        r"mutation",
        r"possession",
        r"tenancy",
        r"lease",
        r"rent\s*control",
        r"eviction",
        r"transfer\s*of\s*property",
        r"registration\s*act",
        r"specific\s*relief",
    ],
    Domain.CONTRACT: [
        r"contract",
        r"agreement",
        r"breach",
        r"specific\s*performance",
        r"damages",
        r"liquidated\s*damages",
        r"arbitration",
        r"clause",
        r"consideration",
        r"promisor",
        r"promisee",
        r"indian\s*contract\s*act",
    ],
    Domain.CRIMINAL: [
        r"criminal",
        r"fir",
        r"first\s*information\s*report",
        r"arrest",
        r"bail",
        r"anticipatory\s*bail",
        r"charge\s*sheet",
        r"ipc",
        r"crpc",
        r"section\s*420",
        r"section\s*406",
        r"cheating",
        r"fraud",
        r"misappropriation",
    ],
    Domain.FAMILY: [
        r"divorce",
        r"marriage",
        r"maintenance",
        r"alimony",
        r"custody",
        r"guardianship",
        r"domestic\s*violence",
        r"dowry",
        r"hindu\s*marriage\s*act",
        r"special\s*marriage\s*act",
        r"muslim\s*law",
        r"succession",
        r"inheritance",
    ],
}


# =============================================================================
# SIDE DETECTION PATTERNS
# =============================================================================

DEFENDER_PATTERNS: List[str] = [
    r"accused",
    r"defendant",
    r"respondent",
    r"received\s+notice",
    r"got\s+notice",
    r"notice\s+received",
    r"sued",
    r"being\s+sued",
    r"infringement\s+notice",
    r"cease\s+and\s+desist",
    r"legal\s+notice\s+(against|to)\s+me",
    r"facing\s+(case|suit|charges)",
    r"defending",
    r"party\s+accused",
    r"charged\s+with",
    r"arrested",
    r"complaint\s+against\s+(me|us)",
    # Prior user / Protection scenarios (trademark)
    r"prior\s+user",
    r"used\s+(from|since)\s+\d{4}",
    r"using\s+(from|since)\s+\d{4}",
    r"how.*protect",
    r"can.*be\s+protect",
    r"unregistered.*protect",
    r"protect.*unregistered",
    r"someone.*registered",
    r"another.*registered",
    r"they\s+registered",
    r"i\s+(was|am)\s+using.*before",
    r"we\s+(were|are)\s+using.*before",
    # Property disputes
    r"encroach",
    r"trespass",
    r"illegal\s+possession",
    r"evict\s+me",
    r"dispossess",
]

ASSERTER_PATTERNS: List[str] = [
    r"plaintiff",
    r"complainant",
    r"petitioner",
    r"want\s+to\s+(file|sue|initiate)",
    r"planning\s+to\s+(file|sue)",
    r"should\s+i\s+(file|sue)",
    r"can\s+i\s+(file|sue)",
    r"send\s+(notice|legal\s+notice)",
    r"claim\s+(damages|compensation)",
    r"asserting",
    r"my\s+(right|claim|property)",
    r"enforce",
    r"infringe(d|ing)\s+my",
    r"violated\s+my",
    r"stolen\s+my",
    r"copied\s+my",
]


# =============================================================================
# DRIFT BLOCKLIST (V3.2 Retained)
# =============================================================================

DRIFT_BLOCKLIST: List[str] = [
    # Policy/History
    "historically",
    "history of",
    "evolution of",
    "legislative intent",
    "parliament intended",
    "policy behind",
    "social purpose",
    "reform",

    # Speculation
    "may develop",
    "might change",
    "could evolve",
    "going forward",
    "upcoming",
    "likely to change",

    # Filler
    "underscores",
    "highlights",
    "notably",
    "importantly",
    "significantly",
    "crucially",
    "it bears mentioning",
    "it is important",

    # Happiness
    "good news",
    "fortunately",
    "luckily",
    "don't worry",
    "rest assured",
    "promising",

    # Abstraction
    "generally speaking",
    "in most cases",
    "typically",
    "usually",
    "commonly",
    "as a rule",
    "more often than not",
]

# Domain-adjacent blocklist (blocked when domain is locked)
ADJACENT_BLOCKLIST: Dict[str, List[str]] = {
    "trademark": ["copyright", "patent", "design registration"],
    "property": ["landlord-tenant", "rent control"],
    "criminal": ["civil suit", "tort", "negligence"],
    "contract": ["criminal liability", "arrest"],
    "family": ["commercial dispute", "trademark"],
}

# Acknowledgment patterns to strip
ACKNOWLEDGMENT_PATTERNS: List[str] = [
    r"(I|we)\s+(see|note|understand|notice)\s+(you|that)",
    r"(you|your)\s+(mentioned|said|provided|have)",
    r"based\s+on\s+(what|your)",
    r"thank\s+you\s+for",
    r"that('s|\s+is)\s+(helpful|useful|good|important)",
    r"the\s+fact\s+that\s+you",
    r"given\s+that\s+you",
]


# =============================================================================
# QUESTION INTENTS BY LAYER
# =============================================================================

LAYER_INTENTS: Dict[Layer, List[str]] = {
    Layer.TRIGGER: [
        "when_it_started",
        "what_triggered",
        "first_incident",
    ],
    Layer.EVIDENCE: [
        "what_documents",
        "proof_available",
        "evidence_gaps",
    ],
    Layer.POSITION: [
        "client_standing",
        "legal_basis",
        "what_relief",
    ],
    Layer.OPPONENT: [
        "opponent_identity",
        "opponent_strength",
        "opponent_weakness",
    ],
    Layer.CONCERN: [
        "biggest_concern",
    ],
    Layer.TIMELINE: [
        "immediate_vs_longterm",
    ],
}

# Question texts for each intent
QUESTION_TEXTS: Dict[str, str] = {
    # Trigger
    "when_it_started": "When did this matter first arise?",
    "what_triggered": "What triggered this dispute?",
    "first_incident": "What was the first incident that brought this to your attention?",

    # Evidence
    "what_documents": "What documents do you have to support your position?",
    "proof_available": "What evidence is currently available?",
    "evidence_gaps": "For which periods do you lack documentation?",

    # Position
    "client_standing": "What is your client's legal standing in this matter?",
    "legal_basis": "What is the legal basis for your position?",
    "what_relief": "What outcome are you seeking?",

    # Opponent
    "opponent_identity": "Who is the opposing party?",
    "opponent_strength": "What is the opponent's strongest argument?",
    "opponent_weakness": "What weaknesses do you see in the opponent's position?",

    # Concern (Hinge)
    "biggest_concern": "What is your biggest concern about this matter?",

    # Timeline (Hinge)
    "immediate_vs_longterm": "Are you seeking immediate relief or planning for long-term resolution?",

    # G0 Side determination
    "side_determination": "Are you defending against a claim or asserting one?",
}

# Intent satisfaction conditions
INTENT_SATISFACTION: Dict[str, str] = {
    "when_it_started": "dates_exist",
    "what_documents": "evidence_types_exist",
    "what_relief": "relief_exists",
    "opponent_identity": "parties_exist",
    "biggest_concern": "concern_asked",
    "immediate_vs_longterm": "timeline_asked",
}


# =============================================================================
# DOMAIN-SPECIFIC QUESTION VARIANTS
# =============================================================================
# Maps (domain, side, question_intent) to domain-specific question templates
# Templates can use {user_start_date}, {opponent_registration_date}, {evidence_types}

DOMAIN_QUESTION_VARIANTS: Dict[Tuple[str, str, str], str] = {
    # -------------------------------------------------------------------------
    # TRADEMARK - DEFENDER
    # -------------------------------------------------------------------------
    ("trademark", "defender", "what_documents"):
        "For prior user defense, the documentary chain is critical. What evidence establishes commercial use predating their registration - invoices, advertisements, trade catalogues, GST returns?",

    ("trademark", "defender", "when_it_started"):
        "Section 34 defense requires proving use before their registration. When exactly did you start commercial use of this mark - month and year if possible?",

    ("trademark", "defender", "what_triggered"):
        "How did this dispute arise? Did they send a cease-and-desist, or did you discover their registration independently?",

    ("trademark", "defender", "evidence_gaps"):
        "Prior user defense fails on gaps. For which years between your start date and their registration do you lack documentary proof?",

    ("trademark", "defender", "proof_available"):
        "For each year of claimed prior use, can you produce at least one dated commercial document - invoice, advertisement, or trade record?",

    ("trademark", "defender", "opponent_identity"):
        "Who is the registered trademark holder - an individual, company, or competitor you know?",

    ("trademark", "defender", "opponent_strength"):
        "What is the registered owner's strongest argument? Do they have evidence of their own earlier use, or are they relying solely on registration?",

    ("trademark", "defender", "biggest_concern"):
        "What worries you most - an interim injunction stopping your business, damages claim, or something else?",

    ("trademark", "defender", "immediate_vs_longterm"):
        "Are you facing an immediate injunction threat requiring urgent court response, or is this a notice you can address through negotiation first?",

    # -------------------------------------------------------------------------
    # TRADEMARK - ASSERTER
    # -------------------------------------------------------------------------
    ("trademark", "asserter", "what_documents"):
        "For infringement action, you need: registration certificate, samples of their infringing use, and evidence of confusion if available. What do you have?",

    ("trademark", "asserter", "when_it_started"):
        "When did you first notice their use of an identical or similar mark?",

    ("trademark", "asserter", "what_triggered"):
        "What brought their infringing use to your attention - market confusion, customer complaints, or direct discovery?",

    ("trademark", "asserter", "opponent_identity"):
        "Who is the infringer - a competitor, a new market entrant, or someone in a different territory?",

    ("trademark", "asserter", "opponent_strength"):
        "Are they likely to claim prior use under Section 34, or will they argue the marks are not similar?",

    ("trademark", "asserter", "biggest_concern"):
        "What is your primary concern - stopping their use immediately, recovering damages, or both?",

    ("trademark", "asserter", "immediate_vs_longterm"):
        "Do you need an emergency injunction to stop immediate harm, or can you proceed through regular litigation?",

    # -------------------------------------------------------------------------
    # PROPERTY - DEFENDER
    # -------------------------------------------------------------------------
    ("property", "defender", "what_documents"):
        "For Section 53A part performance defense, you need: written agreement (even unregistered), payment receipts, and possession proof. What do you have?",

    ("property", "defender", "when_it_started"):
        "When did you take possession of the property, and when was the agreement made?",

    ("property", "defender", "evidence_gaps"):
        "Which elements are missing - written agreement, payment receipts, or proof of possession?",

    ("property", "defender", "opponent_identity"):
        "Who is claiming the property - the original seller, their heirs, or a third-party purchaser?",

    ("property", "defender", "biggest_concern"):
        "What is your immediate fear - eviction, or a court order requiring you to leave?",

    # -------------------------------------------------------------------------
    # PROPERTY - ASSERTER
    # -------------------------------------------------------------------------
    ("property", "asserter", "what_documents"):
        "For title claim, you need: chain of title documents, encumbrance certificate, and revenue records. What can you produce?",

    ("property", "asserter", "when_it_started"):
        "When did your title originate - date of purchase, inheritance, or other acquisition?",

    ("property", "asserter", "opponent_identity"):
        "Who is in adverse possession or disputing your title?",

    ("property", "asserter", "biggest_concern"):
        "Is someone currently in possession, or is this a preemptive action to clear title?",

    # -------------------------------------------------------------------------
    # CONTRACT - DEFENDER
    # -------------------------------------------------------------------------
    ("contract", "defender", "what_documents"):
        "For damages defense under Section 73, you need: the contract, correspondence showing mitigation attempts, and proof challenging their loss calculation. What do you have?",

    ("contract", "defender", "what_triggered"):
        "What triggered the breach claim - your non-performance, or a dispute over contract terms?",

    ("contract", "defender", "opponent_strength"):
        "What losses are they claiming - direct damages, lost profits, or special damages they communicated at contract time?",

    ("contract", "defender", "biggest_concern"):
        "Is the claimed amount accurate, or are they inflating the damages?",

    # -------------------------------------------------------------------------
    # CONTRACT - ASSERTER
    # -------------------------------------------------------------------------
    ("contract", "asserter", "what_documents"):
        "For breach claim, you need: the contract, your performance evidence, and their breach evidence. What can you produce?",

    ("contract", "asserter", "what_triggered"):
        "What exactly did they fail to do - non-delivery, defective performance, or payment default?",

    ("contract", "asserter", "what_relief"):
        "Do you want specific performance (forcing them to perform) or damages (monetary compensation)?",

    # -------------------------------------------------------------------------
    # CRIMINAL - DEFENDER
    # -------------------------------------------------------------------------
    ("criminal", "defender", "what_documents"):
        "For bail application, you need: proof of community ties, character references, and any documents showing false implication. What do you have?",

    ("criminal", "defender", "what_triggered"):
        "What led to the accusation - a business dispute, personal conflict, or something else?",

    ("criminal", "defender", "biggest_concern"):
        "Is arrest imminent, or do you have time to file anticipatory bail?",

    ("criminal", "defender", "opponent_identity"):
        "Who filed the complaint - a business partner, family member, or stranger?",

    # -------------------------------------------------------------------------
    # CRIMINAL - ASSERTER
    # -------------------------------------------------------------------------
    ("criminal", "asserter", "what_documents"):
        "For criminal complaint, you need: evidence of the offense, any written records, and witness details. What do you have?",

    ("criminal", "asserter", "what_triggered"):
        "What is the criminal act - cheating, misappropriation, assault, or something else?",

    ("criminal", "asserter", "opponent_identity"):
        "Who is the accused - someone you know personally, a business associate, or a stranger?",

    # -------------------------------------------------------------------------
    # FAMILY - DEFENDER
    # -------------------------------------------------------------------------
    ("family", "defender", "what_documents"):
        "For maintenance proceedings, you need: income proof, expense evidence, and any proof of spouse's earning capacity. What do you have?",

    ("family", "defender", "what_triggered"):
        "What led to the divorce/maintenance petition - separation, specific incidents, or mutual breakdown?",

    ("family", "defender", "biggest_concern"):
        "Is your main worry the maintenance quantum, child custody, or property division?",

    # -------------------------------------------------------------------------
    # FAMILY - ASSERTER
    # -------------------------------------------------------------------------
    ("family", "asserter", "what_documents"):
        "For divorce petition, you need: evidence of grounds (cruelty incidents, desertion proof, etc.) and marriage certificate. What do you have?",

    ("family", "asserter", "what_triggered"):
        "What is the primary ground for divorce - cruelty, desertion, or mutual consent?",

    ("family", "asserter", "what_relief"):
        "Beyond divorce, what do you need - maintenance, child custody, property division?",
}


# =============================================================================
# LAW POINTS BY (DOMAIN, SIDE)
# =============================================================================

LAW_POINTS: Dict[Tuple[Domain, Side], LawPoint] = {
    # Trademark - Defender
    (Domain.TRADEMARK, Side.DEFENDER): LawPoint(
        section="Section 34",
        act="Trade Marks Act, 1999",
        principle="The rights of a prior user are protected against a later registered proprietor. The defense is complete if continuous use predating registration is established.",
        case="Ramdev Food Products v. Arvindbhai (SC, 2006)",
        extended=[
            "Prior use must be in course of trade (commercial transactions)",
            "Use must be continuous without significant gaps",
            "Use must predate registration or opponent's use",
            "Century Traders v. Roshan Lal (SC, 1978) established commercial use standard",
        ],
        risk="If gaps in use are proved, prior user defense weakens",
        mitigant="Corroborating documentation from multiple sources strengthens continuity",
    ),

    # Trademark - Asserter
    (Domain.TRADEMARK, Side.ASSERTER): LawPoint(
        section="Section 29",
        act="Trade Marks Act, 1999",
        principle="Registration confers exclusive right to use the mark. Infringement occurs when identical or deceptively similar mark is used without authorization.",
        case="Cadila Health Care v. Cadila Pharmaceuticals (SC, 2001)",
        extended=[
            "Deceptive similarity test: Would average consumer be confused?",
            "Phonetic, visual, and conceptual similarity considered",
            "Goods/services relatedness matters for confusion",
            "Well-known marks get broader protection under Section 29(4)",
        ],
        risk="Prior user defense under Section 34 if opponent proves earlier use",
        mitigant="Establish knowledge of registration at time of infringement",
    ),

    # Property - Defender
    (Domain.PROPERTY, Side.DEFENDER): LawPoint(
        section="Section 53A",
        act="Transfer of Property Act, 1882",
        principle="Part performance protects a transferee in possession who has performed their part of the contract, even without registered deed.",
        case="Shrimant Shamrao Suryavanshi v. Pralhad Bhairoba (SC, 2002)",
        extended=[
            "Possession must be in part performance of contract",
            "Transferor cannot eject on ground of incomplete documentation",
            "Payment of consideration strengthens part performance claim",
            "Equity protects possession taken in good faith",
        ],
        risk="If possession is disputed or contract terms unclear",
        mitigant="Evidence of payment receipts, possession timeline, improvements made",
    ),

    # Property - Asserter
    (Domain.PROPERTY, Side.ASSERTER): LawPoint(
        section="Section 54",
        act="Transfer of Property Act, 1882",
        principle="Sale is complete only upon registration. Unregistered sale deed does not convey title.",
        case="Suraj Lamp v. State of Haryana (SC, 2012)",
        extended=[
            "Registration is mandatory for transfer of immovable property",
            "Power of Attorney sales are invalid for transfer",
            "Possession without registration does not create ownership",
            "Specific performance available for enforceable agreements",
        ],
        risk="Adverse possession claims if delay in asserting rights",
        mitigant="File suit within limitation period, seek interim possession",
    ),

    # Contract - Defender
    (Domain.CONTRACT, Side.DEFENDER): LawPoint(
        section="Section 73",
        act="Indian Contract Act, 1872",
        principle="Damages for breach must be actual loss naturally arising or in contemplation of parties. Remote or speculative damages not recoverable.",
        case="Hadley v. Baxendale (applied in Indian courts)",
        extended=[
            "Damages must be proximate, not remote",
            "Special circumstances must be communicated at contract time",
            "Duty to mitigate losses exists",
            "Liquidated damages clause caps liability if reasonable",
        ],
        risk="If special circumstances were known, higher damages possible",
        mitigant="Challenge quantification, show mitigation efforts, invoke liquidated damages cap",
    ),

    # Contract - Asserter
    (Domain.CONTRACT, Side.ASSERTER): LawPoint(
        section="Section 10",
        act="Indian Contract Act, 1872",
        principle="All agreements are contracts if made by free consent of parties competent to contract, for a lawful consideration and lawful object.",
        case="Satyabrata Ghose v. Mugneeram Bangur (SC, 1954)",
        extended=[
            "Frustration requires impossibility, not mere difficulty",
            "Force majeure must be in the contract to be invoked",
            "Specific performance preferred for unique obligations",
            "Quantum meruit available for part performance",
        ],
        risk="Frustration defense or force majeure clause invocation",
        mitigant="Prove contract was capable of performance, breach was willful",
    ),

    # Criminal - Defender
    (Domain.CRIMINAL, Side.DEFENDER): LawPoint(
        section="Section 438",
        act="Code of Criminal Procedure, 1973",
        principle="Anticipatory bail may be granted when person apprehends arrest. Court considers nature of accusation, antecedents, and likelihood of fleeing.",
        case="Siddharam Satlingappa Mhetre v. State of Maharashtra (SC, 2011)",
        extended=[
            "No blanket ban on anticipatory bail for any offense",
            "Bail is rule, jail is exception",
            "Conditions can be imposed: surrender passport, mark attendance",
            "Regular bail under Section 439 after arrest",
        ],
        risk="If custodial interrogation deemed necessary by prosecution",
        mitigant="Cooperate with investigation, demonstrate roots in community",
    ),

    # Criminal - Asserter (Complainant)
    (Domain.CRIMINAL, Side.ASSERTER): LawPoint(
        section="Section 154",
        act="Code of Criminal Procedure, 1973",
        principle="First Information Report must be registered for cognizable offenses. Magistrate can direct registration under Section 156(3) if police refuse.",
        case="Lalita Kumari v. State of UP (SC, 2014)",
        extended=[
            "FIR registration is mandatory for cognizable offenses",
            "Police cannot conduct preliminary inquiry to decide registration",
            "Complaint under Section 200 if FIR not registered",
            "Magistrate can order investigation under Section 156(3)",
        ],
        risk="False case can lead to Section 211/182 prosecution",
        mitigant="Ensure documentary evidence before filing, consult thoroughly",
    ),

    # Family - Defender
    (Domain.FAMILY, Side.DEFENDER): LawPoint(
        section="Section 24",
        act="Hindu Marriage Act, 1955",
        principle="Either spouse may claim maintenance pendente lite (during proceedings). Court considers earning capacity, property, and needs.",
        case="Jasbir Kaur Sehgal v. District Judge Dehradun (SC, 1997)",
        extended=[
            "Interim maintenance during proceedings is common",
            "Earning capacity considered, not just actual earnings",
            "Section 125 CrPC provides alternative maintenance route",
            "Domestic Violence Act provides emergency relief",
        ],
        risk="High maintenance orders if income not disclosed properly",
        mitigant="Full financial disclosure, prove genuine expenses",
    ),

    # Family - Asserter
    (Domain.FAMILY, Side.ASSERTER): LawPoint(
        section="Section 13",
        act="Hindu Marriage Act, 1955",
        principle="Divorce may be granted on grounds including cruelty, desertion, adultery, and irretrievable breakdown. Mutual consent under 13B is fastest.",
        case="Naveen Kohli v. Neelu Kohli (SC, 2006)",
        extended=[
            "Irretrievable breakdown recognized though not statutory ground",
            "Cruelty includes mental cruelty",
            "One year separation required for mutual consent",
            "Cooling period can be waived in genuine cases",
        ],
        risk="Reconciliation attempts may delay proceedings",
        mitigant="Document incidents, establish clear timeline of breakdown",
    ),
}

# Default law point when domain/side combo not found
DEFAULT_LAW_POINT = LawPoint(
    section="General Principles",
    act="Indian Legal Framework",
    principle="Legal rights must be asserted within limitation period. Documentary evidence is crucial for establishing claims or defenses.",
    case="General jurisprudence",
    extended=[
        "Burden of proof lies on the party asserting",
        "Best evidence rule applies to documents",
        "Equity aids the vigilant, not the indolent",
    ],
    risk="Delay can result in limitation defense",
    mitigant="Act promptly, preserve evidence",
)


# =============================================================================
# FRAMEWORK SLICES FOR PROGRESSIVE DISCLOSURE
# =============================================================================

FRAMEWORK_SLICES: Dict[Tuple[str, str, int], str] = {
    # Trademark - Defender - by iteration
    ("trademark", "defender", 1): """Under Section 34 of the Trade Marks Act, 1999, the rights of a prior user are protected against a later registered proprietor. The statutory defense is complete if continuous use predating registration is established. The leading authority is Ramdev Food Products v. Arvindbhai (SC, 2006), which held that honest prior use defeats subsequent registration.""",

    ("trademark", "defender", 2): """Prior use under Section 34 requires four elements: (1) use must be in course of trade, meaning commercial transactions not personal adoption; (2) use must be continuous without significant gaps; (3) use must predate either the registration date or the registered proprietor's own use, whichever is earlier; (4) use must be in relation to the same or similar goods. Century Traders v. Roshan Lal (SC, 1978) established that mere adoption without commercial use is insufficient.""",

    ("trademark", "defender", 3): """Documentary evidence for prior use must establish: date of transaction (proving timeline), parties involved (proving commercial nature), goods sold (proving relatedness), and mark as actually used (proving identity). Single documents create evidentiary weakness; corroboration through multiple sources strengthens the case.""",

    ("trademark", "defender", 4): """The registered proprietor will assert Section 29 exclusivity - registration creates statutory presumption of validity and exclusive right. Counter-arguments: (1) registration does not extinguish prior user rights under Section 34; (2) registration obtained with knowledge of prior user may indicate bad faith; (3) non-use by registered proprietor may support cancellation under Section 47.""",

    ("trademark", "defender", 5): """The strategic heart of this matter is whether continuous commercial use from the claimed start date through the registration date can be proved with contemporaneous documents. Gaps in documentation during this critical window weaken the Section 34 defense.""",

    ("trademark", "defender", 6): """IMMEDIATE PATH: Interim injunction defense - requires prima facie case, balance of convenience, irreparable harm.
LONG-TERM PATH: Full trial with comprehensive evidence, potential counterclaim for cancellation under Section 47.
The choice affects evidence strategy, costs, and settlement leverage.""",

    # Trademark - Asserter - by iteration
    ("trademark", "asserter", 1): """Under Section 29 of the Trade Marks Act, 1999, registration confers exclusive right to use the mark. Infringement occurs when an identical or deceptively similar mark is used without authorization. Cadila Health Care v. Cadila Pharmaceuticals (SC, 2001) established the deceptive similarity test for pharmaceutical products.""",

    ("trademark", "asserter", 2): """Infringement under Section 29 requires proving: (1) valid registration of the mark; (2) use by defendant of identical or deceptively similar mark; (3) use in relation to goods/services covered by registration; (4) use in course of trade. For well-known marks, protection extends under Section 29(4) even to dissimilar goods.""",

    ("trademark", "asserter", 3): """Evidence for infringement: (1) registration certificate proving ownership; (2) samples of infringing use (packaging, advertisements, invoices); (3) proof of confusion (if available); (4) evidence of defendant's knowledge of your registration. Market surveys can establish confusion but are expensive.""",

    ("trademark", "asserter", 4): """Defendant will likely raise: (1) prior user defense under Section 34; (2) honest concurrent user under Section 12; (3) generic/descriptive use argument; (4) challenge to registration validity. Prepare counter-evidence: your registration predates their use, or prove their knowledge of your rights.""",

    ("trademark", "asserter", 5): """The determinative issue is whether defendant's use creates likelihood of confusion among average consumers. If defendant claims prior use, the critical question becomes: who used first in commerce? Documentary proof of first commercial use is essential.""",

    ("trademark", "asserter", 6): """IMMEDIATE PATH: Injunction - requires prima facie case, balance of convenience, irreparable harm to goodwill.
LONG-TERM PATH: Full suit for permanent injunction, damages, delivery up of infringing goods.
Consider: settlement, licensing, or coexistence agreement if defendant has genuine business.""",

    # Property - Defender
    ("property", "defender", 1): """Under Section 53A of the Transfer of Property Act, 1882, part performance protects a transferee in possession who has performed their part of the contract. The transferor is estopped from denying the contract. Shrimant Shamrao Suryavanshi v. Pralhad Bhairoba (SC, 2002) affirmed this equitable doctrine.""",

    ("property", "defender", 2): """Part performance requires: (1) written contract (even if unregistered); (2) possession taken in part performance; (3) consideration paid wholly or partly; (4) acts done in furtherance of contract. The doctrine protects against technical defects in documentation.""",

    ("property", "defender", 3): """Documentary evidence needed: (1) agreement to sell (even if unregistered); (2) payment receipts; (3) evidence of possession - electricity bills, tax receipts, correspondence at address; (4) improvements made to property. Witness testimony from neighbors can corroborate possession.""",

    ("property", "defender", 4): """Plaintiff will argue: (1) possession is permissive not part-performance; (2) no enforceable contract exists; (3) limitation has expired for specific performance; (4) fraud or misrepresentation. Counter: establish continuous possession, payment trail, and conduct consistent with ownership.""",

    ("property", "defender", 5): """The critical question is: can you prove possession was taken pursuant to a contract of sale, not as licensee or tenant? The nature of your entry and continued occupation determines whether Section 53A protection applies.""",

    ("property", "defender", 6): """IMMEDIATE PATH: Resist dispossession, file for declaration of rights and permanent injunction.
LONG-TERM PATH: Suit for specific performance within limitation period (3 years from date fixed for completion or refusal).
Consider: Section 16 Specific Relief Act conditions must be met.""",

    # Property - Asserter
    ("property", "asserter", 1): """Under Section 54 of the Transfer of Property Act, 1882, sale of immovable property of value Rs. 100 or more can only be made by registered instrument. An unregistered sale deed does not transfer title. Suraj Lamp v. State of Haryana (SC, 2012) invalidated Power of Attorney sales as a transfer mechanism.""",

    ("property", "asserter", 2): """For valid transfer you need: (1) registered sale deed; (2) proper stamp duty paid; (3) mutation in revenue records (not conclusive but evidentiary); (4) physical possession. Agreement to sell creates only rights in personam, not in rem.""",

    ("property", "asserter", 3): """Evidence needed to assert title: (1) chain of title documents; (2) encumbrance certificate; (3) revenue records (7/12 extract, khata); (4) possession proof if applicable. Title search should reveal any prior claims or mortgages.""",

    ("property", "asserter", 4): """Defendant may claim: (1) adverse possession (12 years continuous possession); (2) part performance protection under Section 53A; (3) fraud in your chain of title; (4) their own competing claim to title. Prepare: complete chain, proof of possession, limitation analysis.""",

    ("property", "asserter", 5): """The determinative issue is: do you have clear, marketable title that can be established through an unbroken chain of registered documents? Any break in the chain creates vulnerability to adverse claims.""",

    ("property", "asserter", 6): """IMMEDIATE PATH: Injunction against dispossession or encroachment, if possession is threatened.
LONG-TERM PATH: Declaration of title and permanent injunction, recovery of possession if out of possession.
Consider: partition suit if joint property, settlement if competing claims have merit.""",

    # Contract - Defender
    ("contract", "defender", 1): """Under Section 73 of the Indian Contract Act, 1872, damages for breach must be actual loss naturally arising from the breach or loss that was in the contemplation of both parties at the time of contract. Remote or speculative damages are not recoverable.""",

    ("contract", "defender", 2): """Damages must satisfy: (1) proximate causation - breach must directly cause the loss; (2) foreseeability - loss must be in contemplation; (3) certainty - quantum must be proved, not estimated; (4) mitigation - claimant must minimize loss. Hadley v. Baxendale principles apply in India.""",

    ("contract", "defender", 3): """Evidence to defend damages claim: (1) contract terms limiting liability; (2) liquidated damages clause (enforceable if reasonable); (3) proof of mitigation failure by claimant; (4) your attempts to perform or offer to cure; (5) evidence challenging causation of claimed losses.""",

    ("contract", "defender", 4): """Claimant will argue: (1) direct losses naturally flowing from breach; (2) special circumstances were communicated; (3) lost profits if foreseeable; (4) specific performance if damages inadequate. Counter: challenge quantum, causation, foreseeability, and mitigation.""",

    ("contract", "defender", 5): """The key question is: were the claimed special losses communicated to you at the time of contract? If not, only ordinary damages are recoverable. The quantum also matters - can they prove actual loss with documentary evidence?""",

    ("contract", "defender", 6): """IMMEDIATE PATH: Negotiate settlement, offer partial payment if some breach admitted.
LONG-TERM PATH: Contest liability, challenge quantum, invoke limitation clauses.
Consider: arbitration if clause exists, mediation as cost-effective alternative.""",

    # Contract - Asserter
    ("contract", "asserter", 1): """Under Section 10 of the Indian Contract Act, 1872, all agreements are contracts if made by free consent, by competent parties, for lawful consideration and object. Breach entitles the aggrieved party to damages or specific performance under the Specific Relief Act, 1963.""",

    ("contract", "asserter", 2): """To establish breach: (1) valid enforceable contract; (2) your performance or readiness to perform; (3) breach by defendant; (4) resulting loss. For specific performance: contract must be specifically enforceable (unique subject, damages inadequate).""",

    ("contract", "asserter", 3): """Evidence needed: (1) contract document or correspondence showing agreement; (2) your performance evidence; (3) defendant's breach evidence; (4) loss quantification with documents; (5) if seeking specific performance: proof of uniqueness or inadequacy of damages.""",

    ("contract", "asserter", 4): """Defendant may argue: (1) no valid contract (void/voidable); (2) frustration or force majeure; (3) your prior breach; (4) quantum exaggerated; (5) limitation expired. Prepare: address each defense, prove readiness and willingness, document timeline.""",

    ("contract", "asserter", 5): """The critical issue is: can you prove all elements of a valid contract and its breach? If seeking specific performance, can you show the subject is unique or damages truly inadequate?""",

    ("contract", "asserter", 6): """IMMEDIATE PATH: Send legal notice, preserve evidence, negotiate.
LONG-TERM PATH: File suit for specific performance or damages within limitation.
Consider: arbitration if clause exists, interim reliefs if urgent.""",

    # Criminal - Defender
    ("criminal", "defender", 1): """Under Section 438 of the Code of Criminal Procedure, 1973, any person who has reason to believe they may be arrested on accusation of a non-bailable offense may apply for anticipatory bail. Siddharam Satlingappa Mhetre v. State of Maharashtra (SC, 2011) established that there is no blanket ban on anticipatory bail for any offense.""",

    ("criminal", "defender", 2): """For anticipatory bail, court considers: (1) nature and gravity of accusation; (2) antecedents of applicant; (3) possibility of fleeing from justice; (4) whether accusation is made to injure/humiliate; (5) if custodial interrogation is necessary. Bail is rule, jail is exception.""",

    ("criminal", "defender", 3): """Evidence for anticipatory bail: (1) documents showing false implication; (2) proof of good character (job, family ties); (3) assets in India showing roots; (4) medical issues if any; (5) evidence of malafide complaint. Willingness to cooperate with investigation strengthens application.""",

    ("criminal", "defender", 4): """Prosecution will argue: (1) serious nature of offense; (2) need for custodial interrogation; (3) possibility of tampering evidence; (4) flight risk; (5) influence over witnesses. Counter each: show cooperation, offer conditions, demonstrate community ties.""",

    ("criminal", "defender", 5): """The determinative factor is: can the investigation proceed without custodial interrogation? If you can show willingness to cooperate while on bail and that custodial interrogation is not essential, anticipatory bail is likely.""",

    ("criminal", "defender", 6): """IMMEDIATE PATH: File anticipatory bail application before arrest, or regular bail under Section 439 if already arrested.
LONG-TERM PATH: Quashing under Section 482 if case is abuse of process, or defend at trial.
Consider: conditions that court may impose - passport surrender, attendance, etc.""",

    # Criminal - Asserter (Complainant)
    ("criminal", "asserter", 1): """Under Section 154 of the Code of Criminal Procedure, 1973, First Information Report must be registered for any cognizable offense. Lalita Kumari v. State of UP (SC, 2014) made FIR registration mandatory - police cannot refuse or conduct preliminary inquiry for cognizable offenses.""",

    ("criminal", "asserter", 2): """To file FIR: (1) cognizable offense must have occurred; (2) information must disclose commission of offense; (3) first informant need not be victim; (4) if police refuse, approach Superintendent of Police or file complaint under Section 200 before Magistrate.""",

    ("criminal", "asserter", 3): """Evidence for criminal complaint: (1) documents showing offense (contracts, communications for cheating); (2) medical reports for assault; (3) property documents for theft/misappropriation; (4) witness statements; (5) any electronic evidence (preserve carefully).""",

    ("criminal", "asserter", 4): """Accused will seek: (1) anticipatory bail; (2) quashing under Section 482; (3) challenge cognizability; (4) allege civil dispute. Be prepared: show prima facie criminal elements, not just breach of trust but dishonest intention from inception.""",

    ("criminal", "asserter", 5): """The key question is: does your complaint disclose ingredients of a criminal offense, not merely a civil wrong? For cheating (Section 420), you must show dishonest intention at the time of making the promise, not subsequent breach.""",

    ("criminal", "asserter", 6): """IMMEDIATE PATH: File FIR if cognizable, complaint under Section 200 if non-cognizable or police refusing.
LONG-TERM PATH: Pursue investigation, trial as complainant.
Consider: civil remedy may be more effective for recovering money; criminal case may prompt settlement.""",

    # Family - Defender
    ("family", "defender", 1): """Under Section 24 of the Hindu Marriage Act, 1955, either spouse without independent income may claim maintenance pendente lite during matrimonial proceedings. The quantum depends on the other spouse's income, property, and the applicant's needs.""",

    ("family", "defender", 2): """For maintenance defense: (1) disclose true income but claim legitimate expenses; (2) earning capacity of spouse is relevant even if not earning; (3) standard of living is a factor but not controlling; (4) conduct may be relevant but is not a complete bar.""",

    ("family", "defender", 3): """Evidence for maintenance proceedings: (1) income documents (salary slips, returns); (2) expense evidence; (3) assets and liabilities; (4) spouse's qualifications and earning capacity; (5) any evidence of spouse's independent income/support.""",

    ("family", "defender", 4): """Claimant spouse will argue: (1) accustomed standard of living; (2) inability to work; (3) children's expenses; (4) no independent income. Counter: prove earning capacity, show inflated claims, demonstrate financial constraints.""",

    ("family", "defender", 5): """The critical issue is: what is the true financial picture of both spouses? Hidden income on either side, earning capacity versus actual earnings, and legitimate expenses versus inflated claims determine outcome.""",

    ("family", "defender", 6): """IMMEDIATE PATH: Respond to interim maintenance application, negotiate reasonable quantum.
LONG-TERM PATH: Contest divorce grounds if defending marriage, or seek fair settlement.
Consider: mediation may achieve better outcome than contested litigation.""",

    # Family - Asserter
    ("family", "asserter", 1): """Under Section 13 of the Hindu Marriage Act, 1955, divorce may be granted on grounds including cruelty, desertion for two years, adultery, and other specified grounds. Section 13B provides mutual consent divorce with six-month waiting period (can be waived in genuine cases).""",

    ("family", "asserter", 2): """For divorce petition: (1) establish ground - cruelty requires conduct making cohabitation harmful; (2) desertion requires abandonment without consent for two years; (3) mutual consent requires genuine agreement and separation for one year.""",

    ("family", "asserter", 3): """Evidence for divorce: (1) incidents of cruelty with dates and witnesses; (2) medical records if physical cruelty; (3) communications showing breakdown; (4) for mutual consent: separation proof; (5) for desertion: proof of abandonment and attempts at reconciliation.""",

    ("family", "asserter", 4): """Respondent may: (1) deny cruelty/misconduct; (2) file counter for maintenance; (3) allege your misconduct as defense; (4) seek reconciliation to delay. Prepare: solid evidence, timeline of events, proof of irretrievable breakdown.""",

    ("family", "asserter", 5): """The key question is: can you prove the ground you're relying on? For cruelty, one severe incident or pattern of conduct? For irretrievable breakdown (though not statutory), courts increasingly grant divorce when marriage is clearly over.""",

    ("family", "asserter", 6): """IMMEDIATE PATH: Attempt mutual consent if possible (fastest - 6 months to 1 year).
LONG-TERM PATH: Contested divorce petition (2-5 years depending on court).
Consider: custody, maintenance, and property division should be negotiated as package.""",
}


# =============================================================================
# MODE-SPECIFIC WORD LIMITS
# =============================================================================

# Legacy mode-based limits (kept for backwards compatibility)
MODE_WORD_LIMITS: Dict[str, Tuple[int, int]] = {
    "first_response": (150, 230),
    "question_only": (5, 30),
    "hinge": (300, 600),
    "synthesis": (500, 800),
}

def get_iteration_word_limits(iteration: int) -> Tuple[int, int, int]:
    """
    Get word limits and max tokens based on iteration.
    Returns (min_words, max_words, max_tokens).
    """
    if iteration <= 4:
        return (150, 230, 350)      # Iterations 1-4: 150-230 words
    elif iteration in [5, 6]:
        return (300, 600, 900)      # Iterations 5-6 (HINGE): 300-600 words
    elif iteration == 7:
        return (150, 230, 350)      # Iteration 7: back to 150-230 words
    else:
        return (500, 800, 1200)     # Iterations 8-9 (SYNTHESIS): 500-800 words

def get_question_min_words(iteration: int) -> int:
    """Get minimum words required for user input at each iteration."""
    if iteration == 5:
        return 30   # Hinge iteration: min 30 words input
    return 10       # All others: min 10 words input


# =============================================================================
# "LET ME" PHRASES
# =============================================================================

LET_ME_PHRASES: Dict[int, str] = {
    1: "Let me check the statutory position for you.",
    5: "Let me understand the strategic heart of this matter.",
    6: "Let me map your strategic timeline options.",
}
