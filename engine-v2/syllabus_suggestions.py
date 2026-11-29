"""Suggest BCS syllabus topics for an editor to confirm against a story."""

import re
import unicodedata


BPSC_WRITTEN = (
    "https://bpsc.gov.bd/sites/default/files/files/bpsc.portal.gov.bd/forms/"
    "93080aa6_ea3f_4dc7_abec_1df60f8b3a11/BCS%20Written%20Syllabus_forms_1030164849.pdf"
)
BPSC_PRELIMINARY = (
    "https://bpsc.gov.bd/sites/default/files/files/bpsc.portal.gov.bd/psc_exam/"
    "93992bad_97b2_4d13_84eb_902cc36f2d5f/SYLLABUS%20FOR%20BCS%20PRILIMINARY%20TEST.pdf"
)

# Each row links the internal taxonomy tag to a named syllabus section.
TOPICS = (
    ("BD-GOVERNANCE", "bcs_written", "Bangladesh Affairs, Paper II: Constitution and government",
     BPSC_WRITTEN, ("constitution", "parliament", "public administration", "সংবিধান", "জাতীয় সংসদ")),
    ("BD-LAW-JUSTICE", "bcs_written", "Bangladesh Affairs, Paper II: Judiciary",
     BPSC_WRITTEN, ("supreme court", "high court", "judicial review", "হাইকোর্ট", "সুপ্রিম কোর্ট")),
    ("BD-ECONOMY", "bcs_written", "Bangladesh Affairs, Paper I: Economy and development policy",
     BPSC_WRITTEN, ("gdp", "inflation", "development programme", "budget support",
                    "জিডিপি", "মূল্যস্ফীতি", "উন্নয়ন কর্মসূচি", "বাজেট সহায়তা")),
    ("BD-EDUCATION", "bcs_written", "Bangladesh Affairs, Paper I: Education and human resources",
     BPSC_WRITTEN, ("education policy", "admission policy", "school admission", "curriculum",
                    "শিক্ষানীতি", "ভর্তি পদ্ধতি", "শিক্ষাক্রম")),
    ("BD-ENVIRONMENT", "bcs_written", "Bangladesh Affairs, Paper I: Environment and conservation",
     BPSC_WRITTEN, ("coastal protection", "river erosion", "biodiversity", "উপকূল সুরক্ষা", "জীববৈচিত্র্য", "নদীভাঙন")),
    ("INT-ORGANISATIONS", "bcs_preliminary", "International Affairs: International organizations and economic institutions",
     BPSC_PRELIMINARY, ("asean", "international monetary fund", "world trade organization",
                        "world bank", "আসিয়ান", "আন্তর্জাতিক মুদ্রা তহবিল", "বিশ্বব্যাংক")),
    ("INT-RELATIONS", "bcs_preliminary", "International Affairs: Diplomacy and interstate relations",
     BPSC_PRELIMINARY, ("bilateral treaty", "diplomatic relations", "foreign policy",
                        "দ্বিপক্ষীয় চুক্তি", "কূটনৈতিক সম্পর্ক", "পররাষ্ট্রনীতি")),
)


def suggest_topics(item):
    evidence = " ".join([item.get("headline", ""), *[
        fact.get("quote", "") for fact in item.get("facts_en", [])
    ]])
    text = unicodedata.normalize("NFKC", evidence).casefold()
    matches = []
    for tag, track, section, reference, terms in TOPICS:
        matched = [term for term in terms if _matches(term, text)]
        if matched:
            matches.append({
                "topic_id": tag, "track_id": track, "syllabus_section": section,
                "syllabus_url": reference, "matched_terms": matched,
            })
    return matches


def _matches(term, text):
    if term.isascii():
        return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text) is not None
    return term in text
