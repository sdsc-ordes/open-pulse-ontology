Documentation:

the openpulse ontology serves as the central model to which data from various sources describing similar entities is mapped.

There are three types of ontology (raw, canonical and provenance), and each ontology has multiple layers (shapes, enumerations and definitions).

The raw ontology serves as a place where the sources are defined. It's purpose is to capture the maximum level of complexity that we can have. It is merely a union of all of the information we can gather from the platforms. This ontology is built from converting API endpoints, csv columnb names, relational database table headings to classes and properties in RDF.
These concepts make up the "definitions" part of the ontology and contains many terms that are shared across platforms, but are called slightly differently. (For example, the number of stars is stargazers_count on GitHub but star_count on GitLab and Docker Hub.)
The shapes of raw ontology are a way to describe how objects and properties of individual platforms relate to each other (for example, a GitHub repository, schema:SoftwareSourceCode, has at most one pulse:ownedBy, which must point to a schema:Person or an org:Organization.).
The enumerations portion of the ontology contains the various values we repeatedly expect for some properties for each platform (for example, pulse:visibility is one of pulse:PublicVisibility, pulse:PrivateVisibility or pulse:InternalVisibility. GitLab allows all three, Docker Hub only the first two).

A full "quest"/"extraction" run of the various platforms should result in one big trig file containing data that follows the raw ontology. Since this data will contain a lot of duplicate information, and will be hard/confusing/complex to query - a second, more centralized representation of this information needs to exist, and thus another ontology to restrict that representation.

This is where the canonical ontology comes in. It's goal is to create a single representation of each entity/concept that may be used for answering competency questions. It is mostly a subset, and a de-duplicated version of the raw ontology with some fields not existing in any of the raw ontology fields, and is meant to be platform agnostic, unlike the raw graph.

The biggest computational effort lives in between these two representations of information. Some fields from raw will map easily to a central field in the canonical ontology (for example, a person's ORCID iD can come from ORCID, Infoscience, OpenAlex, Zenodo or SNSF, but it is always pulse:orcidIdentifier in the same format, so it carries over as is), where others are less obvious. For fields that do not map cleanly or are not used by the canonical ontology, we do not map them. This information may still be used in deciding how to map a field by an LLM trying to do deduplication or value mapping, but will not be exposed to end user queries/apps.

Lastly - there is the provenance graph. The goal of the provenance graph is to provide a trace of how information flows from an individual data point in a platform, to the finished, queriable canonical graph. Our provenance graph contains information about - which run generated each triple, which version of the tool, what date etc. A person who holds all graphs in one endpoint would be able to query: "I see triple SPO - where does this information come from?" and the answer would look something like "run XYZ on 01.01.2025 from tool with version X extracted triple(s) SPO123 from platform P"

Open questions:
How to do this mapping step from source to raw to canonical is not entirely clear, what would such a mapping look like, how could we make it? There are 33 sources, each with a lot of properties and classes, so an LLM might be able to play a role here, but how do we deal with the harder cases?

