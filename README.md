# FieldKit

> **The Open Architectural Standard & Runtime for Physical AI Operations.**
>
> Engineered by **Neal Frazier Tech (@1nc0gn30)** • **NullAI Platform**  
> Portal: [`https://nullai.tech/fieldkit`](https://nullai.tech/fieldkit) • Domain: [`nullai.tech`](https://nullai.tech)

![FieldKit Physical AI Operating Framework](./banner.png)

---

```
                       ┌──────────────────────────────────────────────┐
                       │                   FIELDKIT                   │
                       │   Real-World Edge AI Operating Specification │
                       └──────────────────────┬───────────────────────┘
                                              │
         ┌────────────────────────────────────┼────────────────────────────────────┐
         ▼                                    ▼                                    ▼
┌──────────────────┐               ┌───────────────────────┐             ┌──────────────────┐
│   PHYSICAL FOV   │               │   TEMPORAL GROUNDING  │             │  WEARER PRIVACY  │
│  Camera / Audio  │               │   Sub-127ms Tracking  │             │  On-Device Vault │
│  Sensors (Glasses│               │   State Transitions   │             │  Voice Isolation │
│  Bodycam, Drone) │               │   Skeletal Overlays   │             │  AES-256-GCM     │
└────────┬─────────┘               └───────────┬───────────┘             └─────────┬────────┘
         │                                     │                                   │
         └─────────────────────────────────────┼───────────────────────────────────┘
                                               │
                                               ▼
                              ┌──────────────────────────────────┐
                              │     PROACTIVE ANTICIPATION       │
                              │ Speaks next step before you ask  │
                              └──────────────────────────────────┘
```

---

## 1. What It Does

**FieldKit** is an open architectural specification, Python SDK, CLI runner, and hardened JSON-RPC 2.0 MCP server (`v2.0.0`) built for real-world physical AI workflows where operators have busy hands, dynamic first-person cameras, and strict on-device privacy requirements.

Where desktop AI tools assume a quiet office, two free hands, unmetered Wi-Fi, and reactive chat loops, **FieldKit** targets frontline operations:
1. **Hands-Busy Operations**: Operators wear gloves, hold tools, steer vehicles, or perform medical procedures.
2. **First-Person POV Sensors**: Video streams tilt, shake, occlude, and pan with the operator's head or body.
3. **Proactive Anticipation**: A deterministic Directed Acyclic Graph (DAG) tracks physical milestones and speaks the next step automatically.
4. **Zero-Egress Biometric Isolation**: Speaker voiceprints and identity records remain encrypted locally with AES-256-GCM (`cryptography`) and fail-closed acoustic gating.
5. **Shareable Mission Links**: `?mission=&step=` deep-links any mission checkpoint — a Copy Mission Link button with one-shot allowlisted prefill (200-char cap, step clamped).

---

## 2. How It Works (Core Architectural Layers)

```
[Layer 5] ── Proactive Orchestration Layer  (Deterministic Acyclic Mission DAG)
[Layer 4] ── Spatial Grounding & Tracking    (3D Skeletal Pinch Raycasting & FOV Matching)
[Layer 3] ── Acoustic Isolation & Timbre    (Fail-Closed Near-Field Voice Gate, 0.0–1.0 m)
[Layer 2] ── Local Cryptographic Isolation   (AES-256-GCM Sovereign Biometric Vault)
[Layer 1] ── Sensor Ingestion & Transport   (Wearable Camera, Audio, IMU Streams)
```

* **Mission DAG Engine (`sdk/python/fieldkit/mission.py`)**: Loads canonical YAML mission files (`schema_version`, `state_machine.steps`, `verification_rules`, `terminal_states`), validates acyclicity on load and at runtime (`StateTransitionError`), and emits step lifecycle events.
* **3D Skeletal Raycasting (`sdk/python/fieldkit/sensory.py`)**: Computes thumb-to-index pinch geometry and intersects the pinch centroid against normalized `[ymin, xmin, ymax, xmax]` hardware target bounding boxes (`RaycastEvaluator.evaluate_pinch_targeting`).
* **Near-Field Voice Gate (`sdk/python/fieldkit/voice.py`)**: Enforces strict `[0.0, 1.0]` meter acoustic proximity bounds and fail-closed cosine similarity speaker verification against an enrolled wearer voiceprint.
* **Biometric People Vault (`sdk/python/fieldkit/vault.py`)**: Uses `cryptography` AES-256-GCM with 256-bit keys, 96-bit random nonces, 128-bit auth tags, explicit memory zeroization on `clear()`, and honest key-management reporting (clearly distinguishing desktop Linux RAM keys from Android StrongBox / TEE enclaves).

---

## 3. CLI & MCP Server Usage (`v2.0.0`)

### Install / Run Portable Executables
```bash
# Install editable Python SDK & console entrypoints
pip install -e .

# Check FieldKit CLI readiness (machine-readable JSON)
fieldkit --status --json

# Run an interactive physical mission from canonical YAML
fieldkit run templates/industrial-repair/mission.yaml

# Run 3D skeletal pinch raycast geometry check
fieldkit test-raycast --json

# Audit local AES-256-GCM biometric vault
fieldkit vault-audit --json

# Launch hardened JSON-RPC 2.0 MCP server over stdio
fieldkit-mcp --stdio
# (or via CLI subcommand)
fieldkit mcp --stdio
```

### FieldKit MCP Server (10 Real SDK-Backed Tools)
Check MCP server status with `fieldkit-mcp --status --json` or configure any MCP host (Claude Desktop, Cursor, Cline, Hermes Agent, Zoth Studio) using the portable command:

```json
{
  "mcpServers": {
    "fieldkit": {
      "command": "fieldkit-mcp",
      "args": ["--stdio"]
    }
  }
}
```

| Tool | Capability |
| :--- | :--- |
| `fieldkit_create_mission` | Create a validated acyclic mission DAG with custom steps and safety rules. |
| `fieldkit_load_template` | Load canonical YAML templates (`industrial_pump`, `tccc_tourniquet`, `datacenter_sweep`). |
| `fieldkit_get_mission_status` | Query current step, progress percentage, verification rules, and elapsed time. |
| `fieldkit_progress_step` | Advance to the next verified DAG checkpoint and emit the next audio cue. |
| `fieldkit_evaluate_fov_frame` | Match detected POV objects against step `verification_rules` + optional 3D `RaycastEvaluator` hit test. |
| `fieldkit_vault_audit` | Inspect live `SovereignBiometricVault` cryptography, key management, and zero-egress status. |
| `fieldkit_verify_raycast` | Run direct 3D thumb/index pinch raycast intersection against a target bounding box. |
| `fieldkit_verify_voice_gate` | Run fail-closed near-field distance (`0.0–1.0 m`) and speaker embedding verification. |
| `fieldkit_list_missions` | List active, completed, and aborted missions plus available canonical YAML templates. |
| `fieldkit_abort_mission` | Safely abort an active mission and record terminal safety state. |

Set `FIELDKIT_STATE_DIR` to enable atomic (`0700`/`0600`) mission state persistence across MCP server restarts. See [mcp/README.md](./mcp/README.md) for full integration examples.

---

## 4. Repository Structure

```
fieldkit/
├── README.md                      # FieldKit overview, CLI & MCP guide
├── SPECIFICATION.md               # Formal RFC-FK-001 operating specification
├── pyproject.toml                 # Python packaging & console_scripts (fieldkit, fieldkit-mcp)
├── bin/
│   └── fieldkit-mcp               # Portable executable MCP server wrapper
├── cli/
│   └── fieldkit                   # Portable FieldKit CLI runner (run, test-raycast, vault-audit, mcp)
├── mcp/
│   ├── fieldkit_mcp_server.py     # Hardened JSON-RPC 2.0 stdio MCP server (10 SDK tools + resources)
│   └── README.md                  # Host integration guide (Claude, Cursor, Hermes, Zoth Studio)
├── sdk/python/
│   ├── setup.py                   # fieldkit-sdk v2.0.0 setuptools manifest
│   └── fieldkit/                  # mission.py, sensory.py, voice.py, vault.py, entrypoints.py
├── templates/
│   ├── industrial-repair/mission.yaml     # 480V LOTO & centrifugal pump mechanical seal overhaul
│   ├── emergency-medical/mission.yaml     # TCCC Care Under Fire extremity tourniquet
│   └── security-inspection/mission.yaml   # Datacenter biometric & anti-tamper seal sweep
├── site/                          # Dual-theme offline-safe interactive FieldKit portal
├── tests/
│   ├── test_fieldkit.py           # SDK, YAML template, vault, voice-gate, and CLI tests
│   └── test_mcp_protocol.py       # Subprocess JSON-RPC 2.0 stdio protocol & persistence tests
└── docs/
    ├── FAQ.md                     # Technical FAQ & industry contrast
    └── TERMINOLOGY.md             # Formal lexicon & architectural definitions
```

---

## 5. Origin, Support & Attribution

Engineered by **Neal Frazier Tech (@1nc0gn30)** • **NullAI Platform**

* **GitHub**: [@1nc0gn30](https://github.com/1nc0gn30) • [@NullAITech](https://github.com/NullAITech)
* **Portal**: [https://nullai.tech/fieldkit](https://nullai.tech/fieldkit) • [https://nullai.tech](https://nullai.tech)
* **Support**: [Buy Us a Coffee](https://buy.stripe.com/3cIfZg27PdKo2D64Ocfw40X) • Solana: `GG2eQbVh8ut1BK6j1A2tz7pSySdLpD38BgyEhGcxdXoK`

---

## License

MIT License. 100% free, open-access, zero paywalls.
