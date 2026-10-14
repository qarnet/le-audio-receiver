---
id: PB-042
title: Establish LC3-only independent reference tooling and rights
status: Review
assignee: []
created_date: '2026-10-03 02:33'
updated_date: '2026-10-13 07:21'
labels:
  - 'size:M'
  - 'area:testing'
  - 'area:audio'
dependencies: []
references:
  - docs/development/independent-firmware-validation-research-20261003.md
priority: p2
type: research
ordinal: 39000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
### Problem
Independent Bluetooth LC3 reference execution and lawful handling of tools, audio and derived artifacts are not provisioned. Local package v1.0.8 contains Win32 tooling; current SIG page advertises v1.0.10. Production liblc3 licensing does not authorize those materials.

### Desired outcome
An evidence-backed approved reference/version/rights/execution contract permits successor work without assuming a Win32 solution or treating LC3plus as LC3.

### Scope
Review actual Bluetooth LC3 tool/package identities, applicable specification/errata/TS/ICS/TCRL versions, EULA and corpus/output terms. Evaluate the owner's Win32 execution ideas before selecting an isolated execution and retention model. Define an explicit go/no-go and reproducibility check.

### Non-goals
Do not choose Wine, Windows or CI topology before refinement, accept legal terms on the owner's behalf, run unapproved downloads/installers, or copy restricted reference material into the repository. LC3-only: no LC3plus implementation, source, vectors or licensing assumptions. Preserve existing regression fixtures, frozen HIL/PCM limits and immutable evidence. No public release, Bluetooth qualification or unrelated PB-013 feature claim.

### Technical context
opencode.json exposes the read-only Bluetooth library. Its README.md, ASSESSMENT.md and LC3_Reference_Binary/Readme.txt distinguish package/script/binary versions and container format. Existing docs/development/audio-validation-handoff-20260925.md supplies prior technical context.
Research: docs/development/independent-firmware-validation-research-20261003.md

### Open questions
Owner's preferred Win32 arrangement; exact package/platform and normative versions; authorized purposes and derived-artifact redistribution; private/local/hosted execution and retention. Unresolved rights do not authorize successor implementation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Retained source/version matrix identifies the selected Bluetooth LC3 package, binary/script hashes, applicable specification/errata and TS/ICS/TCRL; local v1.0.8 is not silently labeled latest.
- [x] #2 Rights decision names tool, audio and derived-output restrictions and the responsible approval; unresolved or prohibited uses produce explicit no-go rather than inferred permission.
- [x] #3 Execution recommendation incorporates the owner's Win32 ideas and states isolation, provenance, platform repeatability and retention requirements without choosing an unreviewed installer path.
- [x] #4 After required approval, repeated reference execution on an authored deterministic sample retains input/configuration/tool/output identities and demonstrates repeatability; if approval is unavailable, the missing prerequisite and successor no-go are recorded.
- [x] #5 No LC3plus tool/code/vector or interchangeable-license assumption forms part of the selected oracle.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Preserve existing owner edits and retain private Windows smoke evidence. 2. Record pinned reference identity, specification/test-version distinctions, explicit owner rights decision, per-source licenses and external-tool boundary in maintained corpus guide. 3. Verify standard-account execution, sealed authored-input repeatability and exclusion of LC3plus/vendor binaries. 4. Record completed technical dependency and remaining separate conformance limits; leave PR-gated acceptance pending, then execute owner-requested PB-043 corpus work.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Owner machine options (2026-10-03): a spare Intel-based NUC currently used for native_sim work could be reinstalled with Windows, or the owner can supply an accessible Windows laptop. No machine is provisioned or selected by this offer alone. Recommendation: dedicated Intel/AMD x86-64 Windows laptop, preserving the Linux NUC for native_sim and isolated Linux/BlueZ work. Microsoft documents 32-bit Windows application execution on x64 Windows through built-in WOW64: https://learn.microsoft.com/en-us/windows/win32/winprog64/running-32-bit-applications . A 32-bit OS is not required; selected LC3 executable and dependency compatibility still require actual smoke/repeatability tests. Existing local v1.0.8 script README identifies Win32 as reference platform and lists Python3/NumPy/SoX plus Cygwin packages for Windows; this is not a completed setup or proof that every conformance dependency runs. Determine actual selected package/platform/versions before provisioning. Prefer bounded command/file access on private LAN/VPN with a normal account and dedicated working directory; no public SSH/RDP exposure, credentials in backlog or persistent privileged execution. Owner must approve applicable terms and permitted artifact handling separately. No vendor tools were executed, no installers run, no reference/corpus/derived artifacts redistributed. LC3plus stays excluded; item remains Backlog pending refinement and execution/rights decision.

Owner direction (2026-10-03): owner is setting up the dedicated Windows laptop and asks autonomous work to continue on independent backlog items meanwhile. Reference execution is held pending provisioned remote access, verified selected tool/dependency readiness and separate applicable rights approval; laptop availability does not constitute EULA acceptance or derived-artifact redistribution approval. Resolve ordinary version/rights research where possible, but do not execute or claim repeatability on an unavailable machine. Successor codec items remain dependency-held, not prematurely In Progress. This hold does not stop PB-052, PB-051, PB-046 or independent PB-053 investigation.

2026-10-04 scope recovery recheck: no provisioned Windows access, verified tool readiness or separate rights approval provided in current session. No reference execution or EULA approval claimed; existing Blocked status and successor no-go remain.

2026-10-05 owner direction: Windows workspace is not ready; keep PB-042 Blocked. Reference execution remains on hold. Provisioned access and tool readiness do not imply approval of applicable rights, EULA terms, or artifact handling; obtain that decision separately before execution.

2026-10-10 owner-authorized Windows diagnostic: owner explicitly accepted LC3 EULA and authorized private reference testing plus laptop setup. Created standard lc3-test account; actual SSH token and every recorded native codec invocation were non-administrative. Existing owner admin SSH access remains verified. No public redistribution of tools, corpus or derived vectors approved. Selected diagnostic package is existing local v1.0.8 ZIP, SHA-256 9d99772922901e36fc76cc783b72334fda0955917b213377cc2c308ddd5854c2; LC3.exe SHA-256 a393dba8c0ebff212d1ccfefbbbe20898f49428572600b2af050efce81c6df24. Actual help identifies encoder/decoder V1.6.1B (2021-06-17), distinct from package version. Pinned I386 executable ran natively on x64 Windows without Nix, WSL, GUI, Python or Cygwin installation. Authored mono integer16 samples encoded and decoded at six rates (8/16/24/32/44.1/48 kHz) and both 10/7.5 ms: 12 operating-point smoke cases, 16 encode/decode pairs, 32 successful native invocations. All decoded WAVs had expected mono/16-bit/rate/sample count and non-silent PCM; all 131 downloaded final artifacts matched independently obtained Windows SHA-256 values. Both 48 kHz/96 kbps cases repeated three times in separate SSH sessions: encoded containers and decoded WAVs byte-identical. 10 ms frames were 120 bytes; 7.5 ms frames 90 bytes. Corrected diagnostic recipes after retained failures: -E/-D must be first argument, and 44.1 kHz/7.5 ms uses documented 95060 rather than 95550 bps. Earlier Windows profile initialization failures also retained; standard-account login subsequently verified. Zero LC3 processes remained at final check. Machine-specific private evidence root: /tmp/opencode/windows-lc3-20261010-9qcb03us, final report verified-results-r2.json; earlier verified-results.json incorrectly marked singleton runs repeatable and is superseded, raw artifacts unchanged. This proves native CLI execution and two-point repeatability only, not production decode comparison, complete conformance, codec qualification or successor acceptance. Official SIG LC3 1.0 page fetched today lists v1.0.8, differing from earlier v1.0.10 note; exact normative specification/errata/TS/ICS/TCRL matrix remains to be settled rather than silently relabeling historical research. Full Python/Cygwin/SoX runner not provisioned or executed. Status and acceptance criteria unchanged; no PR-gated completion claimed.

2026-10-10 refinement for owner-requested tracked corpus: Windows access, standard-account native execution and owner EULA acceptance are verified. Owner now explicitly directs repository tracking of rights-cleared source audio and reference-generated data while keeping LC3.exe external. Select existing v1.0.8/V1.6.1B solely as a pinned custom-regression oracle, not latest software or full conformance. Official page difference resolved: LC3 1.0 lists v1.0.8; LC3 1.0.1 lists v1.0.10. Current shared download identities are TS.p5 and ICS.p1; TCRL pkg104 applicability belongs to full-conformance follow-up. Ready scope is the portable reference/version/rights/execution contract supporting the requested initial 48 kHz 96 kbps corpus, with those full-conformance limits explicit.

2026-10-13 complete prescribed conformance lane needs nine EBU SQAM FLAC tracks named10,27,35,40,50,53,60,69,70; absent from reviewed external Bluetooth library, installed liblc3 tree and retained Bluetooth test-resource root. Official EBU SQAM page states: By downloading this file you agree not to use this material for commercial purposes other than as a R&D tool. Prior owner acceptance covers selected Bluetooth reference EULA/executable, not new EBU download agreement. No SQAM download or new term acceptance performed. Explicit owner authorization required for private R&D download/use; keep audio/vendor tools/excerpts outside Git and do not substitute custom stimuli as prescribed-corpus conformance. Official source https://tech.ebu.ch/publications/sqamcd (direct fetch403; actual text retrieved through Brave grounded page content). Independent custom decoder diagnosis and quiet physical DSP/relative capture work continued; no conformance/qualification claim.

2026-10-13 owner explicitly authorizes EBU SQAM download/use for this non-commercial open-source R&D product and permits optional repository tracking with notices. Acquisition authorized; preserve licensing notices wherever stored. Redistribution grant is not established by non-commercial purpose or notices alone, so recordings remain external unless actual EBU/copyright terms establish repository redistribution permission. No SQAM audio is automatically relicensed under project MIT/Apache notices. Prescribed vendor script pins https://qc.ebu.io/testmaterial/523/1/download/ SHA2567d6fcd0fc42354637291792534b61bf129612f221f8efef97b62e8942a8686aa. Continue approved prescribed decoder tests without substituting custom signals or changing limits.

2026-10-13 approved SQAM acquisition completed privately: archive175545976bytes matches prescribedSHA7d6fcd0fc42354637291792534b61bf129612f221f8efef97b62e8942a8686aa, nine required FLAC tracks extracted/hash-recorded with licensing notices under /tmp/opencode/ebu-sqam-private-20261013-r1. No vendor scripts/installers executed or recordings committed. Native Win32 reference execution currently access-blocked: two approved-key StrictHostKeyChecking SSH attempts to lc3-test@192.168.178.20 return No route to host; read-onlyroute resolveslocalenp6s0/192.168.178.65 and neighbor192.168.178.20 isFAILED. Agent cannot power/connect/correct owner laptop network without missing access/identity. No permissive SSH/hostkey/network changes or Wine/platform substitution used. Prescribed reference-output generation requires restored native Windows access; independent Linux/DSP work continues.

2026-10-13 owner-restored Windows access verified and new approved private SQAM preparation/reference execution completed. Pinned original SoX Win32 archive SHA-256 8072cc147cf1a3b3713b8b97d6844bb9389e211ab9e1101e432193fad6ae6662 downloaded to exclusive external evidence, no installer/admin/PATH changes or vendor scripts run. Standard-user pinned LC3 reference generated twice-repeatable outputs for all nine prescribed inputs at both initial durations. Original SQAM/SoX notices retained externally; private execution permission does not establish redistribution grant. Maintained preparation script and machine-local /tmp/opencode/sqam-reference-20261013-r1 capture provenance; frozen original 72-case corpus remains untouched.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Technical reference dependency verified for owner-directed custom corpus. Maintained contract: docs/testing/independent-lc3-resources.md; architectural proposal: docs/adr/0004-frozen-independent-lc3-corpus.md. Owner accepted EULA, authorized standard-account Windows execution and now directed tracking rights-cleared inputs and generated fixtures while excluding vendor software. Pinned v1.0.8 archive/V1.6.1B executable identities and both 48 kHz geometries are verified by native repeated execution and sealed private evidence; no LC3plus used. Version-page discrepancy resolved as LC3 1.0 versus 1.0.1, with TS.p5/ICS.p1/TCRL pkg104 identified separately from historical package TS.p01/script v0.6.3. This contract supports custom regression only; complete normative applicability and conformance execution remain PB-050 scope. No PR-gated Done transition or human acceptance claimed.
<!-- SECTION:FINAL_SUMMARY:END -->
