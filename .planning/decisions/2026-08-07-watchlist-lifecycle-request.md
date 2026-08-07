# Design Change Request: Introduce a First-Class Watchlist System

After reviewing the current architecture, I've realized the repository is centered around **current holdings only**. I want to redesign it so that it supports the complete investment research lifecycle, including companies that I am researching but have not yet purchased.

The watchlist should be considered a **first-class feature**, not an afterthought.

## Goal

The repository should support the following lifecycle:

```
Idea discovered
      ↓
Watchlist
      ↓
Research
      ↓
Buy
      ↓
Holding
      ↓
Sell
      ↓
Archive
```

Research should begin **before capital is invested**, and all research should remain attached to the company throughout its lifecycle.

---

## Design Principles

1. A company should have **one canonical research file** for its entire lifetime.
2. Buying or selling a stock should **not require copying or recreating research**.
3. The AI should continue updating the same thesis regardless of whether I own the stock.
4. Portfolio-specific information should only exist when the company is actually held.
5. Watchlist companies should receive nearly the same depth of research as current holdings.

---

## Preferred Architecture

Instead of separate `watchlist/` and `positions/` folders, redesign the repository around a single canonical directory.

Example:

```
securities/
    BBCA.md
    BBRI.md
    CBDK.md
    ASII.md
    TLKM.md
    AMMN.md
```

Each company has one research file.

The frontmatter should contain a lifecycle field such as:

```yaml
status: WATCHLIST
```

or

```yaml
status: HOLDING
```

or

```yaml
status: SOLD
```

or

```yaml
status: REJECTED
```

The status determines which workflows, reports, and automations apply.

---

## Watchlist Requirements

A watchlist company should support:

* Investment thesis
* Why the company is interesting
* Fair value estimate
* Buy zone
* Conviction
* Risk assessment
* Expected catalysts
* Thesis invalidators
* Quarterly research updates
* News tracking
* Earnings tracking
* Watch priority
* Date added
* Reasons for not buying yet
* Data gaps requiring further research

The AI should continuously improve these research files over time.

---

## Holding Requirements

When a company becomes a holding, the same research file should gain portfolio-specific information such as:

* Position size
* Cost basis
* Current allocation
* Stop loss
* Take-profit targets
* Prediction ledger
* Position history
* Event log

No research should be duplicated.

---

## Archive Requirements

When a position is sold, the research should remain available for future learning.

The file should record:

* Exit reason
* Final return
* Whether the thesis succeeded or failed
* Lessons learned
* Prediction outcomes

This allows future post-mortem analysis.

---

## Required Changes

Review the entire repository design and determine which documents, schemas, workflows, CI validations, automation, reports, and future phases need to change to support this lifecycle.

Specifically:

* Identify every affected document.
* Explain why each change is necessary.
* Propose the updated architecture.
* Update repository structure if needed.
* Update schemas and validation rules.
* Update planning documents.
* Ensure backward compatibility with existing holdings.
* Avoid duplicate concepts or duplicated research.

Do not simply bolt a watchlist onto the existing design. Instead, redesign the architecture so that watchlist companies and holdings are different lifecycle states of the same canonical security.

Finally, explain the advantages and disadvantages of this approach compared to the existing holdings-only architecture, and identify any downstream phases that will require modification because of this redesign.
