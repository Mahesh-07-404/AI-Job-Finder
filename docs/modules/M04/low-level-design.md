# M04 design

Use one async engine per explicit database lifecycle and one session per unit of work. SQL migrations own DDL. Relational keys and query columns accompany validated, versioned snapshots for lossless historical reads. The private schema grants only backend runtime capabilities. Storage is a separately authorized HTTP operation.
