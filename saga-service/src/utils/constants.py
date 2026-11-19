from src.utils.helper import password_hash

DUMMY_HASH = password_hash.hash("dummypassword")

API_KEY_PREFIX = "hm_live_"
MAX_PAYLOAD_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 64 * 1024
