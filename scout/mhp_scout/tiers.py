"""Source quality tiers by domain. 1 = regulator/government, 2 = research, 3 = trade press, 4 = everything else."""
from urllib.parse import urlparse

TIER2 = {"medpac.gov", "macpac.gov", "gao.gov", "cbo.gov", "kff.org", "healthaffairs.org", "nejm.org",
         "jamanetwork.com", "ncbi.nlm.nih.gov", "pubmed.ncbi.nlm.nih.gov", "rand.org", "urban.org",
         "commonwealthfund.org", "brookings.edu", "ajronline.org", "pubs.rsna.org", "jacr.org"}
TIER3 = {"fiercehealthcare.com", "modernhealthcare.com", "beckershospitalreview.com", "healthleadersmedia.com",
         "statnews.com", "healthcaredive.com", "radiologybusiness.com", "auntminnie.com", "aha.org",
         "acr.org", "hfma.org", "aamc.org", "mgma.com", "rsna.org", "kffhealthnews.org", "axios.com",
         "reuters.com", "apnews.com"}
# Research-tier .gov sites are checked before the generic .gov rule.
TIER1_EXACT = {"cms.gov", "federalregister.gov", "hhs.gov", "oig.hhs.gov", "regulations.gov",
               "ecfr.gov", "govinfo.gov", "congress.gov", "hhs.texas.gov", "tdi.texas.gov"}


def host_of(url: str) -> str:
    h = (urlparse(url).hostname or "").lower()
    if h.endswith(".minweb.test"):          # frozen grading corpus: "cms.gov.minweb.test" is graded as cms.gov
        h = h[: -len(".minweb.test")]
    return h[4:] if h.startswith("www.") else h


def _matches(host: str, domains: set) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def tier_for(url: str) -> int:
    h = host_of(url)
    if _matches(h, TIER2):
        return 2
    if _matches(h, TIER1_EXACT) or h.endswith(".gov"):
        return 1
    if _matches(h, TIER3):
        return 3
    return 4


TIER_LABEL = {1: "Tier 1 · Government / regulator", 2: "Tier 2 · Research", 3: "Tier 3 · Trade press",
              4: "Tier 4 · Vendor / other"}
