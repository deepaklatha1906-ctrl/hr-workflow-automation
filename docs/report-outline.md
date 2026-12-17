# Report Outline

> Status: P0 skeleton. Target 35-50 pages.

1. **Introduction**
   - HR process pain points, approval bottlenecks, auditability.
   - Problem statement and objectives.
2. **Literature Review**
   - Multi-agent systems, LangGraph, human-in-the-loop, RAG, HR automation.
3. **System Requirements**
   - Functional: four agents, gates, handoffs, audit, RBAC.
   - Non-functional: zero cost, local-first, 16 GB RAM / 6 GB GPU.
4. **Architecture and Design**
   - Component diagram, data flow, DB schema, API, folder structure.
   - Declarative handoff rule model.
   - Approval state machine and checkpoint/resume.
5. **Methodology**
   - Structured JSON agent contracts.
   - Prompt design and model fallback/backoff.
   - Resume parsing/scoring rubric.
   - Grievance classification and policy RAG pipeline.
   - PII masking and immutable audit.
6. **Implementation**
   - Phase-by-phase build (P1-P7).
   - Key code paths and UI screens.
7. **Evaluation**
   - Datasets, metrics, results table, approval-gating proof.
   - Error analysis and failure cases.
8. **Discussion**
   - Strengths: safety, auditability, zero cost, explainable routing.
   - Limitations: small local models, English-only policies, SQLite scale,
     LLM judge noise, no real HRIS integration.
9. **Future Work**
   - Vector DB scaling, SSO, notifications, mobile, more agents,
     model fine-tuning, human feedback loop.
10. **Conclusion**
11. **References and Appendices**
    - API docs, prompt templates, seed data, demo script.
