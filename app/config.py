# app/config.py
RXNAV = "https://rxnav.nlm.nih.gov/REST"
RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"
RXCLASS_BASE = "https://rxnav.nlm.nih.gov/REST"
DAILYMED_BASE = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
# How many alternatives to return per conflicted drug

HTTP_TIMEOUT = 8
FAST_MODE = True
MAX_SETIDS_SCAN = 3

# Suggestions limits
MAX_ALTERNATIVES = 5
MIN_ALTERNATIVES_FALLBACK = 3
REQUIRE_VERIFIED_LABEL = False  