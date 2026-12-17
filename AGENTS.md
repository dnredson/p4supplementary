# P4Docker / P4FlowForge — reproduction workflow

## Scope and current phase
Phase R0: reproduce the historical TCP versus custom-protocol forwarding experiment before any supplementary tail-latency analysis. Do not start a full campaign without the researcher's approval. Agreement is an empirical question, not an optimization target.

## Source control
- Import the exact locally validated baseline on a dedicated branch, preserving source provenance, patches, schema, setup scripts and tests. Do not replace historical files with adapted ones.
- Use small commits and pull requests; record the exact commit and configuration for each run. Never force-push.
- This repository is public. Do not commit unpublished manuscripts, reviewer correspondence, historical numerical references, private paths/credentials, raw captures, image exports or results unless the researcher explicitly approves publication. Keep those locally; record sanitized manifests when appropriate.
- Preserve failed attempts and all valid results locally. Never overwrite an output directory.

## R0 technical gates
1. Preserve the historical P4FlowForge Docker image, Scapy and Poisson algorithm. Verify image ID/digest and the exact source hashes. Document all adaptations; original JSON-to-P4 generator and exact experimental revision are not established.
2. Use the historical P4Docker environment and dedicated compiler (p4c-bm2-ss 1.2.4.6); Docker API 1.43; shared volume mounted at /codes. Preserve other containers and historical artifacts.
3. Confirm both BMv2 switches load the same compiled P4 artifact; validate positive and negative custom forwarding, TCP forwarding and preservation of custom header fields. Record the actual parser, table keys, actions, and topology.
4. Verify CPU affinity/frequency on the hypervisor, VM resources, clock/timestamp units and wraparound, source/receiver packet identity, actual offered and received rates, drops/duplicates, and payload integrity. Report limitations honestly.
5. Prefer the closest viable per-packet Scapy mode for the first reproduction pilot. The original L3 send() differs from L2 sendp(); persistent sockets are a separate adaptation, not an interchangeable baseline. Preserve original protocol-specific timing (TCP batches and paced custom traffic), and log actual achieved rates. If per-packet fails to sustain target load, retain results and diagnose; do not silently replace it with persistent mode. Predefine any diagnostic comparison before executing it.
6. Pilot: TCP and Custom at 100, 200, 300, 400 messages/s; 64 seconds each, discard first and last 2 seconds, divide middle 60 seconds into 30 contiguous 2-second slices. Freeze order, seeds and validity criteria before run. Pilot is diagnostic, not the final reproduction.
7. Full reproduction after approval: one continuous 32-minute run per condition; discard first and last minute, divide middle 30 minutes into 30 consecutive 1-minute slices. Compute the unweighted mean of slice means, sample SD (ddof=1) and historical nominal 95% normal CI half-width (1.96*SD/sqrt(30)); retain unrounded results. Report temporal dependence and do not call slices independent runs. If historical counting-based slicing differs, report it separately as sensitivity, with provenance. Historical CI calculation provenance is not fully established.
8. Compare against a frozen local reference of published means and error bars, recording absolute and relative differences, rate trends and TCP/Custom contrasts. Do not select runs, change clocks, alter measurement boundaries, tune resources or choose transmission mode based on proximity to historical values. Do not equate overlapping intervals with equivalence. Any equivalence margin requires independent scientific justification and researcher approval.
9. If the new results differ, retain them and investigate implementation/hardware differences; prioritize a reproduction on the original Optiplex hardware. No synthetic data may be represented as measured results.

## Access and reporting
- If agent sandbox or OS permissions prevent Docker access, report exact blocker; ask the operator to execute the narrow command in a trusted terminal. Do not bypass sandbox restrictions, make the Docker socket world-writable, or grant unrestricted sudo.
- Run measurements from VM-local storage. Export approved archives to the shared directory only after execution. Avoid concurrent experiment traffic and unnecessary activity.
- For each stage report commit SHA, manifest, logs, all condition outcomes, validity failures, deviations, and next decision.
- Keep percentile analysis and reviewer response separate until R0 has been reviewed by the researcher.
