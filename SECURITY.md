# Security — v0.7.0

**Critical:** the new trusted Python runner is not a hardened sandbox. It runs code
with the researcher's operating-system permissions. Never pass untrusted autonomous
agent code to --trusted-python. Candidate execution is opt-in; the catalog validator
executes only trusted generator-owned source after full canonical regeneration and
artifact checks, never a changed private reference file from an input bundle.
The worker runs in a fresh temporary directory with no shell, isolated Python import
mode, JSON inputs without expected outputs, a nominal timeout, and result-size
checking. It does not prevent file/network access, introspection, child processes,
or protect against hostile output/resource exhaustion. Docker isolation is planned
for container execution; until then this is trusted local research only.

Catalog SQL authorization derives table/column allowlists from trusted generators.
The validator rejects unknown inventory, symlinks/hard links, oversized artifacts,
digest mismatches, tampered contracts, and files inconsistent with generation.
Batch admission moves generated invalid/duplicate tasks to quarantine, and does not
add them to the manifest. It does not automatically move user-provided bundles.


Use only locally generated and trusted task bundles in this prototype. The project is not
a hardened sandbox or exposed service.

Controls implemented:
- Public/private contract split and strict Pydantic extra-field rejection.
- Fixed artifact names, regular file checks, symlink rejection and input-size bounds.
- SHA-256 artifact integrity checks and logical seed reproduction.
- SQLite URI read-only mode, query_only, trusted_schema off, restrictive authorization
  of table reads and a limited built-in function list.
- Single SQL statement, result-row ceiling, SQL/value limits, progress callback for
  a one-second nominal deadline, and connection cleanup.
- No provider keys, arbitrary subprocesses, OS shell tools, network use or host mounts.

Security limits:
- Same OS process, same user's filesystem permissions. Never give an untrusted agent
  access to the full repo or private bundle.
- The evaluator and validator accept trusted local paths only. No strong protection
  from concurrent tampering, malicious SQLite binaries, process resource exhaustion,
  or filesystem hard links. The nominal SQLite deadline is not a hard OS timeout.
- Hash manifests are not digital signatures. A malicious party with source-code and
  file access can regenerate artifacts. The grader checks output, not reasoning.
- Candidate query restrictions are defense in depth, not a proof about SQLite itself.

Before integrating an untrusted agent, implement containerized non-root workers, separate
public artifact mounts, network restriction, CPU/memory/process/time limits, lifecycle
cleanup, trusted evaluator service, defense against symlinks/hard links and host
credentials, and adversarial security tests. Docker CLI was unavailable for this run;
a Docker worker implementation is now present but not live-verified in this workspace.

Report vulnerabilities privately to the repository maintainer; do not publish secrets
or exploit details in a public issue. Future deployment must define an appropriate
coordinated disclosure channel.


## Additional v0.2 safeguards

- Explicit version dispatch and duplicate JSON-key rejection at CLI boundary.
- Portable relative artifact path rules, visibility-specific artifact roles and
  reference validation. The pilot still requires its exact flat bundle layout.
- Private seed, lineage, dataset/split, oracle and rubric; no private fields in the
  public task schema. This does not detect arbitrary semantic leakage in free text,
  guarantee seed secrecy, or protect against a person with the full repository.
- Public/private canonical digest binding, task identity checks and separate
  researcher-only validation receipts. Receipts and metadata are not signed;
  rerun validation before scoring, and protect them as private.
- Configurable SQL-byte/result-row/nominal progress timeout bounds. Memory, hard OS
  deadline and token enforcement are not implemented.
- Within-manifest family-disjoint checks only. Authentic lineage/global cross-dataset
  contamination and process isolation remain future work.

## Worker isolation and provider boundaries
The Docker CLI plan uses a local explicitly selected trusted image, non-root user,
read-only root, no host mounts, no network, no extra capabilities, no-new-privileges,
memory/CPU/PID limits, bounded stdout, and a named container cleanup check. CLI and
daemon trust are prerequisites. The user must verify a local context and image;
a compromised daemon/image or kernel is outside this prototype's guarantees.
The worker receives candidate source and inputs, never expected answers. It is
not a hardened adversarial grader: code can inspect or interfere with its own
container process. Timeout includes launch overhead; this may reduce effective
candidate time. Genuine isolation, resource behavior, adversarial and cleanup
testing on Docker-capable hosts remain prerequisites for production use.
Provider agents receive only declared public text, with a bounded prompt, explicit
network opt-in, no redirects, environment-based keys and sanitized failures. A
provider may retain sent synthetic data. PublicWorkspace is a capability-style
interface for trusted in-process adapters, not a sandbox for arbitrary plugins.
Local registry digests detect inconsistency, not malicious rewriting of all
checksums; it is single-writer and not a signed or access-controlled store.

## Agent evaluation and tracking boundaries
Trace data excludes raw candidate source, hidden outputs and raw preview
responses. Provider requests contain only declared public observations, still
potentially retained by an external API. Action adapter code is trusted and
cooperatively bounded; neither the policy deadline nor the local SQL preview
is a hard OS sandbox. Model-generated Python execution has no host fallback.
The SQLite tracker stores local researcher-only contract digests and outcomes,
not provider secrets. Checksums detect accidental inconsistency, not deliberate
rewrites by somebody with database write access. Optional external review or
embedding files are unverified inputs. DevOps fixtures never contact live services.

## v0.26.0 additions

The research archive includes private answers, cases, and executable references;
do not distribute complete bundles to evaluation agents. Only the public view
and unlabeled evaluation JSONL are appropriate agent inputs. The split registry
requires direct-parent continuity and audits transitive lineage; lexical checks
cannot guarantee semantic or external pretraining decontamination. The authored
adversarial reward probes are regression controls, not a security guarantee.
Python submissions remain trusted-only unless the Docker isolation backend is
available and verified. Local model loading requires explicit local safetensors
weights and disables remote code and downloads; optional training dependencies
and actual model execution were not available in the verified environment.

## Final release local API controls

The server binds only 127.0.0.1. Set a unique 24+-character local token; all API
operations require Bearer authentication. It validates host/origin, caps body
size, blocks transfer encoding for writes, bounds queue/tasks/export sizes,
and rate limits the local caller. Jobs persist SQLite states and events,
fail interrupted jobs on restart, and allow one failed-job retry. User inputs
accept registered families and strict task IDs, not arbitrary filesystem paths.
Declared public artifact downloads are validated and hash checked; complete
private bundles are not served. No user Python or provider invocation from the
API. These controls are not a production multi-tenant security boundary.
Local dependency consistency passed; pip-audit advisory scan is a CI step,
not executed here. No real Docker, remote CI or browser isolation run occurred.
