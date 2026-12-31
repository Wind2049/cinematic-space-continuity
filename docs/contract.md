# Semantic contract (R2)

The input is one strict JSON object, unique keys, at most 1 MiB, schema `story-continuity/2`. Inputs must be regular files: FIFOs, devices, sockets and final-entry symlinks are refused. R1 must be intentionally migrated and fully revalidated, not treated as a compatible version. Scene, actor, state, transition, assets, events and shot records use explicit identifiers; ordered lists do not infer identity. Numeric coordinates are finite and bounded.

| Record | Meaning and required behavior |
|---|---|
| Scene | Stable ID/revision, meters or relative units, x/right y/forward z/up, nondegenerate directed 2D action axis, fixed object anchors with center, dimensions, heading and evidence |
| Actors / state | Stable ID and appearance version, positive height; foot-root position and independent body/head/yaw/gaze/support at explicit timestamps; actor gaze target has a state at the same time |
| Transitions | Every successive state pair per actor covered exactly once; hold preserves state, continuous identifies authored movement, ellipsis is prohibited within a participating actor's shot |
| Timing | Shot intervals begin at zero and meet without gaps/overlaps; cast actors each have explicit boundary states; all authored in-shot states and adjacent transitions are retained in the handoff; each overlapping event mapped exactly once per shot and clipped to that shot; an event cannot outlast sequence |
| Cameras | Finite position/target/up, nondegenerate orientation, horizontal FOV and aspect; same-side cuts and explicit endpoints preserve the directed line side; axial or reorientation exceptions require reasons |
| References | Ordered list of ID, version, declared digest, subject, role and allowed duties; duplicate declared content SHA across IDs prohibited; use only permitted role/subject and current actor version; conflicting action/camera/sound/appearance duties for one subject rejected |
| Background / visibility | Stable anchor IDs (unique per shot), declared near/middle/far and evidence, occlusion/visibility not guessed; absent or unknown states never supply pixels |
| Review | Source space digest must equal the scene, actors, states and transitions; claimed review is recorded separately and remains unauthenticated by this program |

Reference role map:

| Role | Allowed duties |
|---|---|
| environment | environment |
| appearance | appearance |
| layout, storyboard | layout and camera |
| style | style |
| motion | action |
| audio | sound |
| start_frame, end_frame | corresponding exterior sequence boundary only |

Every attachment declaration must match independently inspected real assets before downstream rendering. The tool will not claim that declared SHA values are actual file hashes, nor accept a fictitious review as a verified user approval. Its structural verdict can pass while external verification is missing. A host must check the true external confirmation and attachments; no automatic send capability exists.

## Handoff event semantics

The output catalogue is the only place an event text is repeated verbatim from source. All per-shot event entries are references, not fresh scripts or separate performances. For an event on [1,3] split by a cut at time 2, the first shot receives clip [1,2] with continues_to_next, and the following shot receives [2,3] with continues_from_previous. Both use the same event ID. Their shot-relative and event-relative intervals are separate. If dialogue word timing or subphrase placement is essential, author explicit event timing first; no automatic transcription or forced rewording occurs.
