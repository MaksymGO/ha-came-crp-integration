# Protocol documentation and source-data guide

Read the repository-level `AGENTS.md` before editing these files.

## Evidence handling

- Keep [`CRPServices_data_2.8.3.xml`](CRPServices_data_2.8.3.xml) as the exact
  source artifact. Do not reformat, normalize, translate, or regenerate it.
- Cite the CRPServices version when documenting model support. An active
  `AllowedCommand` is evidence of declared support in that dataset, not proof
  that the command was tested on physical hardware.
- Separate evidence levels explicitly: vendor/model table, static firmware or
  app analysis, emulator, live protocol acknowledgement, and observed physical
  movement.
- Preserve model identity as automation class plus board ID. Include the source
  version when listing model names or command support.

## Protocol documentation

- Document frame variants separately when flags, addressing, or checksums
  differ. Do not present one checksum or header convention as universal CRP.
- Distinguish a command's application-level ID from its encoded CRP command
  item. For example, `OPEN_PARTIAL` ID 4 encodes as `10 04`; `OPEN_PEDESTRIAN`
  ID 64 encodes as `10 40`.
- Include concrete packet examples only when captured or reproducibly derived;
  label synthesized examples and their assumptions.
- Record unresolved behavior and physical-test limits next to the relevant
  claims. Do not silently turn a hypothesis into a specification.
- Keep docs concise enough for contributors to find the model-support table,
  frame formats, command mapping, and limitations quickly.
