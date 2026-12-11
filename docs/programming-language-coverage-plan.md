# Programming and Software Engineering Coverage Plan

**Status:** Curriculum and evaluation plan only. No programming-language mastery or model training is claimed.

## Why a folder is not mastery

Uploading or indexing a programming reference does not update model weights. A model can retrieve documentation without having learned to write, debug, test, or maintain software. ARIA must be evaluated on unseen tasks, not judged by how many files were collected.

The current uploaded-file triage identifies one substantial technical reference: a Turkish Blender Graph Editor API/operator document (1,066 lines), plus a likely duplicate. That is useful for a narrow Blender/Python API topic; it is not a general computer-science curriculum and does not establish coverage of the user's entire "Bilişim" folder. The available inventory does not currently establish a complete, verified file manifest for a separate Bilişim folder.

## Coverage map

Treat these as separate learning tracks. A language name in this list is a target for curriculum design, not a claim of capability.

### Core programming languages
- Python
- JavaScript and TypeScript
- Java
- C and C++
- C#
- Go
- Rust
- Kotlin
- Swift
- PHP
- Ruby
- Dart
- SQL

### Web platform
- HTML, CSS, accessibility, responsive design
- Browser APIs, DOM, events, storage, networking
- HTTP, REST, WebSocket, JSON, authentication concepts
- Frontend architecture, state, forms, testing
- Backend services, APIs, queues, caching

### Computer science foundations
- Algorithms and data structures
- Complexity and trade-offs
- Operating systems, processes, threads, memory
- Networking and distributed systems
- Databases, transactions, indexing, data modeling
- Compilers, interpreters, parsing, type systems
- Discrete mathematics and logic

### Software engineering
- Git, code review, branching, release practices
- Unit, integration, end-to-end, property-based testing
- Debugging, profiling, observability
- Secure coding, threat modeling, secrets handling
- Architecture, modularity, maintainability
- Build systems, package managers, dependency management
- Documentation, API design, versioning
- Deployment, CI/CD, containers and reproducible builds

### Specialized tracks
- Mobile: Android/Kotlin, iOS/Swift, cross-platform frameworks
- Desktop: Windows, Linux, macOS application patterns
- Data and ML: NumPy, pandas, PyTorch, model evaluation, data governance
- Graphics and 3D: Blender Python API, geometry, materials, animation
- Embedded and robotics: C/C++, microcontrollers, sensors, real-time constraints

## Required source record

Every source must have:
- Canonical title and URL or original-file identity
- Creator/publisher and version/date
- Exact revision or checksum
- License text and attribution obligations
- Explicit basis for training, redistribution, and derivative use
- Language, topic tags, and intended learning outcomes
- Extraction method and extraction warnings
- Duplicate-group identity
- Human reviewer and approval status

Do not ingest private code, credentials, proprietary code without permission, dependency folders, generated build output, or user data. A package's presence on a computer does not grant rights to train on its contents.

## Quality gates

1. **Inventory:** list every file, type, size, checksum, and archive nesting; report unreadable and missing files.
2. **Rights:** verify source ownership, license, attribution, and intended training rights. Unknown means hold.
3. **Extraction:** preserve code blocks, indentation, filenames, language versions, API signatures, and links. Record extraction failures.
4. **Deduplication:** exact hash plus normalized and semantic duplicate review; keep provenance for merged records.
5. **Technical review:** compile or execute runnable examples in isolated, resource-limited environments where safe; pin toolchain versions.
6. **Security review:** reject examples that expose secrets or teach harmful exploitation; retain safe defensive material with context.
7. **Learning structure:** turn references into concise concepts, worked examples, exercises, debugging cases, and version-aware notes.
8. **Evaluation:** keep held-out tasks that do not appear in training. Measure correctness, tests passed, explanation quality, security, and maintainability.
9. **Release gate:** only approved records enter a training manifest. Passing format checks is not proof of correctness or mastery.

## Mastery benchmark

For each language/framework, build a separate held-out suite covering:
- Syntax and semantics
- Data types, control flow, functions, modules, and error handling
- Standard library and package ecosystem
- Data structures and algorithms
- File, network, and database operations
- Unit tests and debugging
- Refactoring and code review
- Security and performance
- Version migration and compatibility

Use multiple difficulty levels and tasks authored independently from the training examples. Require executable tests for coding tasks. Report per-topic scores and failure examples; never collapse them into a single "knows the language" badge.

## Suggested staged order

1. Python fundamentals, testing, debugging, and algorithms.
2. HTML/CSS/JavaScript/TypeScript and web application architecture.
3. SQL, data modeling, HTTP, APIs, and backend engineering.
4. C/C++ fundamentals, memory, and embedded concepts.
5. Java/Kotlin and C#/.NET application development.
6. Go and Rust for systems and services.
7. Swift, PHP, Ruby, Dart, and additional ecosystems.
8. Specialized domains: ML, mobile, desktop, Blender/3D, networking, and robotics.

This is a practical sequence, not a claim that the list covers every programming language. Languages and frameworks change; each track needs versioned sources and refreshed tests.

## Current decision

- Programming curriculum plan: documented.
- Verified complete Bilişim-folder inventory: not established.
- Rights-cleared programming corpus: not established.
- Programming-language benchmark suite: not implemented.
- ARIA training on these materials: not performed.
- Training approval: **false** until source, rights, technical quality, and held-out evaluation gates are satisfied.
