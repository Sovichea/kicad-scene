# Library v1 contract

The files in this directory define the structural envelopes. `library.py` additionally verifies counts, content hashes, identity and cross-record links. Metadata and native geometry nodes are intentionally extensible; clients must ignore unknown optional fields and must reject unknown schema versions. See [compiler documentation](../../docs/LIBRARY-COMPILER.md) for semantics, coordinate conventions, static traversal and limitations.
