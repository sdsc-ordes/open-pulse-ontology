# Source-Faithful Platform Ontologies & Ontology-Guided Mapping Proposal

## 1. Motivation & Design Goal

The Open Pulse ecosystem ingests scholarly, software, and institutional metadata from over 30 upstream platforms and datasets (`open-pulse-sources`) and unifies them into the Open Pulse Ontology (`raw` substrate → `canonical` graph + `prov` RDF-star lineage).

Previously, upstream schemas were implicit:
- Upstream HTTP JSON / XML / Parquet fields were normalized ad hoc in Python adapters, SQL tables, or declarative YAML field rules without a formal machine-readable schema for the **upstream source payload itself**.
- Normalizing field names twice (once into an intermediate source dialect, and a second time into `pulse:` / `schema:`) created drift between live API payloads, test fixtures, search indices, and mapping configurations.

`src/platforms/<name>/` introduces a **zero-translation, source-faithful ontology layer** — one standalone 4-file Turtle package per upstream platform under `https://openpulse.science/ontology/platforms/<name>#` — designed to:
1. Mirror **verbatim upstream wire field names** (`gitHub:stargazers_count`, `huggingFace:pipeline_tag`, `huggingFace:cardData`, `zenodo:conceptdoi`, `orcid:orcid-identifier`, `ror:geonames_details`, `openAlex:cited_by_count`) while using self-documenting **camelCase platform prefixes** (`gitHub:`, `huggingFace:`, `dataCite:`, `openAlex:`, `infoScience:`) that never collide with standard RDF prefixes (`dc:`, `datacite:`, `oa:`).
2. Validate raw upstream JSON payloads **directly via JSON-LD `@vocab`** with zero key renaming.
3. Encode **machine-readable mapping alignments and semantic trap guards** (`skos:exactMatch`, `skos:closeMatch`, `rdfs:subPropertyOf`, `skos:notation`, `skos:editorialNote`) so downstream extractors and indexers can statically verify `source_contract` paths, datatypes, transforms, enum tables, and mapping coverage against `ontology-shapes-raw.ttl` and `ontology-shapes-canonical.ttl`.

---

## 2. Architecture: Four-Layer Separation of Concerns

```mermaid
flowchart LR
    W["1. Upstream Wire Payload (REST JSON / OAI-PMH / Dump)"]
    P["2. Platform Ontology (src/platforms/<name>/ — verbatim keys, open SHACL)"]
    R["3. Open Pulse Raw Substrate (src/ontology/*-raw.ttl — pulse:* per-run slices)"]
    C["4. Open Pulse Canonical Graph (src/ontology/*-canonical.ttl — unified, closed SHACL)"]

    W -->|"JSON-LD @vocab (0 key renames)"| P
    P -->|"Declarative mapping (checked against platform + raw shapes)"| R
    R -->|"Entity clustering + merge policy + RDF-star provenance"| C
```

| Layer | Namespace | Naming & Shape Rules | Role |
|---|---|---|---|
| **Platform (`src/platforms/<name>/`)** | `https://openpulse.science/ontology/platforms/<name>#` | **Properties:** verbatim upstream wire keys (`snake_case`, `camelCase`, `kebab-case`).<br>**Classes:** PascalCase (`gitHub:Repository`, `gitHub:License`).<br>**Shapes:** standalone, `sh:closed false`, no `sh:minCount`, nested objects via `sh:node`. | Formal contract of what the upstream platform emits; guides & validates ingestion (`raw` JSON) and mapping rules. |
| **Raw (`src/ontology/*-raw.ttl`)** | `https://open-pulse.epfl.ch/ontology#` (`<.../raw#>`) | Harmonized `pulse:` / `schema:` / `org:` predicates, `PlatformProfile` per account, `sh:closed false`, devoid of `sh:minCount`. | Pre-unification substrate stored per `pulse:ExtractionOutput` named graph (`urn:pulse:output:{run}:{platform}`). |
| **Canonical (`src/ontology/*-canonical.ttl`)** | `https://open-pulse.epfl.ch/ontology#` | Deduplicated entities, functional `sh:maxCount 1` caps, `sh:closed true`. | Query-facing unified knowledge graph (`urn:pulse:graph:canonical`). |
| **Provenance (`src/ontology/*-provenance.ttl`)** | `https://open-pulse.epfl.ch/ontology#` (`<.../provenance#>`) | `pulse:ExtractionRun` + RDF-star winner annotations on canonical triples. | Explains which `pulse:ExtractionOutput` & `pulse:SourceSnapshot` produced each canonical assertion (`urn:pulse:graph:prov`). |

---

## 3. Conventions Across All 33 Platform Packages

Each directory `src/platforms/<name>/` contains four Turtle files:

1. **`<name>-definitions.ttl`**
   - `owl:Ontology` header (`owl:versionInfo` locked to `ontology-definitions-canonical.ttl`).
   - Classes typed `a rdfs:Class, owl:Class` (PascalCase) with `skos:prefLabel`, `skos:definition`, and `rdfs:subClassOf` / `skos:exactMatch` links to `pulse:`, `schema:`, `org:`, `prov:`, `scholar:`, etc.
   - Properties typed `a rdf:Property` (+ `owl:DatatypeProperty` or `owl:ObjectProperty`) using **verbatim upstream wire keys** (stripping internal indexing columns such as `Chunk`, `ingested_at`, or synthetic `size_kb` / `is_archived` renames).
   - Mapping guidance predicates:
     - `skos:exactMatch` / `rdfs:subPropertyOf` → target `pulse:*` or `schema:*` property when semantics match directly (e.g. `gitHub:subscribers_count skos:exactMatch pulse:watcherCount`).
     - `skos:closeMatch` + `skos:editorialNote` → target property when a value transform is required (e.g. integer-to-string `gitHub:id` → `pulse:platformInternalId`, `web_iri` normalization on `gitHub:homepage` → `schema:url`, or `enum` lookup on `gitHub:visibility` → `pulse:visibility`).
     - `skos:editorialNote` (`"TRAP: ..."`) → explicit negative guard preventing common upstream pitfalls (e.g. `gitHub:watchers_count` mirroring `stargazers_count`, `gitHub:size` in KiB vs `pulse:fileCount`, `gitHub:spdx_id` `"NOASSERTION"` sentinel, `huggingFace:gated` returning boolean `false` *or* string `"auto"` / `"manual"`, Infoscience `"Last, First"` author order).
2. **`<name>-enumerations.ttl`**
   - Controlled vocabularies declared as `a rdfs:Class, owl:Class ; rdfs:subClassOf schema:Enumeration` (compatible with `shacl-play` + `tools/python/docs/inject_enumerations.py`).
   - Every enumeration individual carries `skos:notation "<exact_wire_value>"` (the literal string emitted by the upstream API) and `skos:exactMatch pulse:<TargetIndividual>` wherever a corresponding Open Pulse enumeration value exists.
3. **`<name>-shapes.ttl`**
   - Standalone open `sh:NodeShape`s (`sh:closed false`, no `sh:minCount` constraints so partial or `null`-valued upstream records validate cleanly without `sh:targetClass` collisions against closed canonical shapes).
   - Nested JSON objects (such as `repository.license` or `repository.owner`) are validated via `sh:nodeKind sh:BlankNodeOrIRI ; sh:node <prefix>:<NestedShape>`, allowing untyped nested JSON objects to validate without injecting `"@type"` into nested dicts.
   - Wire timestamps accept both `xsd:dateTime` RDF literals and ISO-8601 `xsd:string` values via `sh:or`, supporting both direct JSON-LD `@vocab` wrapping and typed RDF `.rete` graphs.
4. **`<name>-combined.ttl`**
   - Generated artifact produced by `tools/python/build/combine_ontology.py` (verified in CI via `--check` and validated against `src/quality-checks/shacl-shacl.ttl` by `tools/python/checks/validate_platforms.py`).

### Zero-Translation JSON-LD `@vocab` Validation Pattern

Because property local names match the upstream JSON keys verbatim and JSON-LD ignores `"key": null` entries automatically, any raw API response can be validated against `<name>-combined.ttl` without transforming keys:

```json
{
  "@context": {
    "@vocab": "https://openpulse.science/ontology/platforms/github#"
  },
  "@id": "https://github.com/sdsc-ordes/gimie",
  "@type": "Repository",
  "id": 575353541,
  "node_id": "R_kgDOIksyxQ",
  "name": "gimie",
  "full_name": "sdsc-ordes/gimie",
  "stargazers_count": 13,
  "watchers_count": 13,
  "subscribers_count": 3,
  "visibility": "public",
  "license": {
    "key": "apache-2.0",
    "name": "Apache License 2.0",
    "spdx_id": "Apache-2.0",
    "url": "https://api.github.com/licenses/apache-2.0"
  }
}
```

---

## 4. How Platform Ontologies Guide Ingestion & Declarative Mapping Development

### 4.1 Upstream Ingestion Fidelity (`open-pulse-sources`)
1. **Lossless `raw` Wire Persistence:** Every index store's `raw` JSON column preserves the complete upstream wire object matching `src/platforms/<name>/` (rather than SDK repr stubs or renamed subsets), ensuring new ontology properties can be projected without re-harvesting upstream APIs when cached `raw` payloads exist.
2. **Service Discovery (`/v2/manifest` & Catalog Metadata):** `open-pulse-sources` tags each index and `.rete` dataset with its `ontology_iri` (`https://openpulse.science/ontology/platforms/<name>#`) and `ontology_prefix` (`gitHub`, `huggingFace`, etc.) so consumers can resolve the exact source schema programmatically.

### 4.2 Static Mapping Verification & Coverage Auditing (Downstream Extractors)
1. **Typed `source_contract` Codegen:** SHACL reader tools parse `src/platforms/<name>/<name>-combined.ttl` (following `sh:node` into nested models and `skos:notation` into `Literal[...]` wire enums) to generate typed Pydantic source contracts (`github.rest.repository`, `huggingface.rest.model`, `zenodo.rest.record`, `orcid.rest.person`, `ror.rest.organization`, `infoscience.rest.item`).
2. **Compile-Time Mapping Checks:**
   - **Dot-path existence:** Every `sources: [license.spdx_id]` or `sources: [runtime.hardware]` rule in declarative YAML mappings is checked against the platform `NodeShape` graph.
   - **Mock vs. Live Provider Parity:** Both mock test fixtures and live provider outputs validate against the same generated platform model, preventing adapter renames (such as `type` → `account_type`) from silently breaking mappings in production.
   - **Transform & Datatype Safety:** Mapping a plain `xsd:string` URL field (`gitHub:homepage`, `gitHub:blog`) into an `sh:IRI` target (`schema:url`) requires `transform: web_iri`; mapping a wire enum (`gitHub:visibility`) into `pulse:VisibilityEnumeration` verifies that every `skos:notation` value is covered and maps to its `skos:exactMatch` target.
3. **Coverage & Gap Reports + New-Source Scaffolding:**
   - Querying `(platformProp, skos:exactMatch|skos:closeMatch|rdfs:subPropertyOf, pulseProp)` across `<name>-definitions.ttl` and `ontology-shapes-raw.ttl` automatically identifies unmapped upstream fields (e.g. `gitHub:is_template` → `pulse:isTemplate`, `gitHub:id` → `pulse:platformInternalId`, `gitHub:node_id` → `pulse:platformNodeId`) and scaffolds declarative YAML mapping files for new platforms (Hugging Face, Zenodo, GitLab, RenkuLab, Docker Hub, OpenAlex).
   - Retaining validated platform records per source enables direct **Platform → Raw Substrate** projection across all runtimes (deterministic, hybrid, and LLM) with exact per-source graph attribution.

---

## 5. Registry of Platform Ontologies (`src/platforms/`)

| Directory (`src/platforms/<name>/`) | Prefix | Namespace IRI | Primary Upstream Wire / Schema Authority |
|---|---|---|---|
| `biosyslit` | `biosyslit:` | `https://openpulse.science/ontology/platforms/biosyslit#` | Biodiversity Literature Repository (Plazi / Sibils / Zenodo `biosyslit`) |
| `c4dt` | `c4dt:` | `https://openpulse.science/ontology/platforms/c4dt#` | EPFL Center for Digital Trust (`c4dt`) Factory Showcase schema |
| `cordis` | `cordis:` | `https://openpulse.science/ontology/platforms/cordis#` | EU CORDIS / EURIO (`s66:`) RDF & Parquet schema |
| `crossref` | `crossRef:` | `https://openpulse.science/ontology/platforms/crossref#` | Crossref REST API `/works` & Public Data File schema |
| `datacite` | `dataCite:` | `https://openpulse.science/ontology/platforms/datacite#` | DataCite REST API / Metadata Schema 4.5 & PID Links |
| `dblp` | `dblp:` | `https://openpulse.science/ontology/platforms/dblp#` | DBLP Computer Science Bibliography XML/RDF & Parquet schema |
| `deps-dev` | `depsDev:` | `https://openpulse.science/ontology/platforms/deps-dev#` | Google Open Source Insights (`deps.dev`) API v3 & BigQuery schema |
| `dockerhub` | `dockerHub:` | `https://openpulse.science/ontology/platforms/dockerhub#` | Docker Hub REST API v2 (`/v2/repositories` & `/tags`) |
| `ecosyste-ms` | `ecosysteMs:` | `https://openpulse.science/ontology/platforms/ecosyste-ms#` | Ecosyste.ms REST APIs & Rete OSS/Science/Papers/Services schema |
| `enac-it4research` | `enacIt4research:` | `https://openpulse.science/ontology/platforms/enac-it4research#` | EPFL ENAC-IT4Research catalog & showcase schema |
| `epfl-graph` | `epflGraph:` | `https://openpulse.science/ontology/platforms/epfl-graph#` | EPFL GraphAI / GraphOntology API & relational tables |
| `ethz-research-collection` | `ethzResearchCollection:` | `https://openpulse.science/ontology/platforms/ethz-research-collection#` | ETH Zurich Research Collection (DSpace 7.6 REST & OAI-PMH XOAI) |
| `figshare` | `figshare:` | `https://openpulse.science/ontology/platforms/figshare#` | Figshare REST API v2 & OAI-PMH (`oai_datacite` 28 item-type sets) |
| `gharchive` | `ghArchive:` | `https://openpulse.science/ontology/platforms/gharchive#` | GH Archive public GitHub timeline NDJSON & RDF-star event schema |
| `github` | `gitHub:` | `https://openpulse.science/ontology/platforms/github#` | GitHub REST API v3 & GraphQL v4 (`socialAccounts`) |
| `gitlab` | `gitLab:` | `https://openpulse.science/ontology/platforms/gitlab#` | GitLab REST API v4 (`/api/v4/projects`, `/groups`, `/users`) |
| `gotriple` | `goTriple:` | `https://openpulse.science/ontology/platforms/gotriple#` | GoTRIPLE SSH Discovery Platform API & 27 MORESS disciplines |
| `huggingface` | `huggingFace:` | `https://openpulse.science/ontology/platforms/huggingface#` | Hugging Face Hub REST API (`models`, `datasets`, `spaces`, `papers`, `users`, `organizations`) |
| `imaging-plaza` | `imagingPlaza:` | `https://openpulse.science/ontology/platforms/imaging-plaza#` | EPFL/SDSC Imaging Plaza software & algorithm catalog ontology |
| `infoscience` | `infoScience:` | `https://openpulse.science/ontology/platforms/infoscience#` | EPFL Infoscience (DSpace-CRIS 7.6 REST API & export schema) |
| `oamonitor` | `oaMonitor:` | `https://openpulse.science/ontology/platforms/oamonitor#` | Swiss Open Access Monitor (OAM-CH) Document API |
| `openaire` | `openAire:` | `https://openpulse.science/ontology/platforms/openaire#` | OpenAIRE Graph dump v11.1.1 (14 entity/relation tables & RDF) |
| `openalex` | `openAlex:` | `https://openpulse.science/ontology/platforms/openalex#` | OpenAlex REST API (`works`, `authors`, `institutions`, `sources`, `topics`, `funders`) |
| `opencitations` | `openCitations:` | `https://openpulse.science/ontology/platforms/opencitations#` | OpenCitations Index & Meta schemas (OCDM / SPAR aligned) |
| `orcid` | `orcid:` | `https://openpulse.science/ontology/platforms/orcid#` | ORCID Public REST API v3.0 (`kebab-case` wire schema) |
| `orkg` | `orkg:` | `https://openpulse.science/ontology/platforms/orkg#` | Open Research Knowledge Graph (ORKG REST API v2 & RDF vocabulary) |
| `oss-github-benchmark` | `ossGithubBenchmark:` | `https://openpulse.science/ontology/platforms/oss-github-benchmark#` | Digital Sustainability OSS GitHub Benchmark (Swiss institutions) |
| `renkulab` | `renkuLab:` | `https://openpulse.science/ontology/platforms/renkulab#` | RenkuLab v2 Data Services REST API (`projects`, `groups`, `users`, `data_connectors`) |
| `ror` | `ror:` | `https://openpulse.science/ontology/platforms/ror#` | Research Organization Registry (ROR REST API v2) |
| `snsf` | `snsf:` | `https://openpulse.science/ontology/platforms/snsf#` | Swiss National Science Foundation (SNSF Data Portal bulk CSV/API schema) |
| `swissubase` | `swissUbase:` | `https://openpulse.science/ontology/platforms/swissubase#` | SWISSUbase Research Data Catalogue REST API & DDI schema |
| `wikidata-ontology` | `wikidataOntology:` | `https://openpulse.science/ontology/platforms/wikidata-ontology#` | Wikidata Class Ontology (`P279` hierarchy, statements & instance counts) |
| `zenodo` | `zenodo:` | `https://openpulse.science/ontology/platforms/zenodo#` | Zenodo REST API (`/api/records` & `/api/communities`) & Parquet schema |
