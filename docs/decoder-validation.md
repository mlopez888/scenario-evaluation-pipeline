# Decoder validation

The narrow reader was checked against Waymo's published
[Scenario proto](https://github.com/waymo-research/waymo-open-dataset/blob/master/src/waymo_open_dataset/protos/scenario.proto)
using the first five records of one private Motion Dataset v1.3.1 validation
Scenario-proto TFRecord shard. The shard SHA-256 was
`272260d9e724f429fd41ede3bbbb4776a6eb08aa419486317f6a2896205d3e18`.
This first-record sample is a convenience check, not representative sampling.

An independent private schema-based reader compared scenario IDs, all
timestamps, current indices, track IDs and types, all validity flags, and
x/y at selected valid time steps. Matches were 5 scenario IDs, 455
timestamps, 5 current indices, 305 track IDs, 305 track types, 27,755
validity flags, and 926 selected valid x/y pairs. Maximum absolute
differences were 0 s for timestamps and 0 m for both coordinates.
Coordinates at other time steps were not compared.

Waymo's generated parser was not available in this Python 3.14 macOS ARM
environment. A private attempt to obtain protobuf tooling failed because
PyPI was unreachable. No TensorFlow package was installed. This check
therefore establishes agreement with an independent reader of the published
fields, not agreement with Waymo's generated parser or validation of fields
the pipeline does not decode.

Raw shard bytes, per-track comparisons, and private outputs were kept
outside Git. This project is independent of Waymo and does not report an
official Waymo benchmark metric.
