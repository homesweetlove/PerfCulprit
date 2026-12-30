"""Limits shared by encoder and decoder."""

# Clients may nest documents in documents, 16 levels were not enough for them.
MAX_DEPTH = 512
# Largest single read from a stream, small enough for slow serial links.
READ_CHUNK = 2048
