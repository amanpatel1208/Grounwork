import { useState } from "react";
import { api } from "../api.ts";
import { Chip, Modal, Spinner, type Tone } from "./ui.tsx";

interface DemoPreset {
  id: string;
  badge: string;
  tone: Tone;
  summary: string;
  name: string;
  company: string;
  role: string;
  domain: string;
  linkedinUrl: string;
  notes: string;
}

const DEMO_PRESETS: DemoPreset[] = [
  {
    id: "scenario-1-happy-path",
    badge: "Happy Path",
    tone: "good",
    summary: "Public tech leader; generates verified signals & grounded draft.",
    name: "Guillermo Rauch",
    company: "Vercel",
    role: "CEO",
    domain: "vercel.com",
    linkedinUrl: "https://www.linkedin.com/in/rauchg",
    notes: "[Scenario 1: Happy Path] Prominent public tech leader; generates verified launch signals and grounded draft."
  },
  {
    id: "scenario-2-sensitive-news",
    badge: "Sensitive Guardrail",
    tone: "warn",
    summary: "Tests layoff & restructuring suppression from outreach copy.",
    name: "Alex Chen",
    company: "Klarna",
    role: "VP Operations",
    domain: "klarna.com",
    linkedinUrl: "https://www.linkedin.com/in/alexchen-ops-demo",
    notes: "[Scenario 2: Sensitive News] Tests layoff & restructuring suppression guardrail; excludes negative news from outreach."
  },
  {
    id: "scenario-3-missing-footprint",
    badge: "Needs Info Halt",
    tone: "neutral",
    summary: "Stealth company with no web data; safely halts before drafting.",
    name: "Jordan Miller",
    company: "Acme Stealth Analytics",
    role: "Head of Finance",
    domain: "",
    linkedinUrl: "",
    notes: "[Scenario 3: Missing Footprint] Fictional stealth company with no web/domain data; LangGraph safely halts at Needs Info."
  },
  {
    id: "scenario-4-ambiguous-identity",
    badge: "Ambiguous Identity",
    tone: "neutral",
    summary: "Common name without domain/URL; stops to prevent misidentification.",
    name: "David Smith",
    company: "Summit",
    role: "Director",
    domain: "",
    linkedinUrl: "",
    notes: "[Scenario 4: Ambiguous Identity] Extremely common name without company domain or profile URL; stops to prevent misidentification."
  }
];

export function NewProspect({
  onClose,
  onCreated,
  simulated
}: {
  onClose: () => void;
  onCreated: (prospectId: string) => void;
  simulated: boolean;
}) {
  const [selectedPresetId, setSelectedPresetId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [domain, setDomain] = useState("");
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function applyPreset(preset: DemoPreset) {
    setSelectedPresetId(preset.id);
    setName(preset.name);
    setCompany(preset.company);
    setRole(preset.role);
    setDomain(preset.domain);
    setLinkedinUrl(preset.linkedinUrl);
    setNotes(preset.notes);
    setError(null);
  }

  function clearForm() {
    setSelectedPresetId(null);
    setName("");
    setCompany("");
    setRole("");
    setDomain("");
    setLinkedinUrl("");
    setNotes("");
    setError(null);
  }

  async function submit() {
    if (!name.trim() || !company.trim()) {
      setError("Name and company are required.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { prospectId } = await api.create({
        name: name.trim(),
        company: company.trim(),
        role: role.trim() || undefined,
        domain: domain.trim() || undefined,
        linkedinUrl: linkedinUrl.trim() || undefined,
        notes: notes.trim() || undefined
      });
      onCreated(prospectId);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      title="New prospect"
      subtitle="Select a demo scenario preset or enter prospect details manually."
      width={660}
      onClose={onClose}
      footer={
        <>
          <span className="muted small">{simulated ? "Simulated mode" : "Gemini live"}</span>
          <div className="spacer" />
          <button className="btn" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" onClick={submit} disabled={busy}>
            {busy ? <Spinner /> : null} Run research
          </button>
        </>
      }
    >
      {error ? <div className="banner banner-bad">{error}</div> : null}

      <section className="preset-section" aria-label="Demo scenario presets">
        <div className="preset-section-head">
          <span className="field-label">Demo scenario presets</span>
          {selectedPresetId ? (
            <button type="button" className="link-btn small" onClick={clearForm}>
              Clear / Manual entry
            </button>
          ) : (
            <span className="muted small">Click a preset to pre-fill &amp; edit</span>
          )}
        </div>
        <div className="preset-grid">
          {DEMO_PRESETS.map((preset) => {
            const active = selectedPresetId === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                className={`preset-card ${active ? "is-selected" : ""}`}
                onClick={() => applyPreset(preset)}
                aria-pressed={active}
              >
                <div className="preset-card-top">
                  <Chip tone={preset.tone}>{preset.badge}</Chip>
                  {active ? <span className="preset-selected-mark">✓ Selected</span> : null}
                </div>
                <div className="preset-card-title">
                  {preset.name} <span className="muted">· {preset.company}</span>
                </div>
                <p className="preset-card-desc">{preset.summary}</p>
              </button>
            );
          })}
        </div>
      </section>

      <div className="form-grid">
        <label className="field">
          <span className="field-label">Name *</span>
          <input
            className="text-input"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Maya Chen"
            autoFocus
          />
        </label>

        <label className="field">
          <span className="field-label">Company *</span>
          <input
            className="text-input"
            value={company}
            onChange={(event) => setCompany(event.target.value)}
            placeholder="e.g. Northwind Analytics"
          />
        </label>

        <label className="field">
          <span className="field-label">Role</span>
          <input
            className="text-input"
            value={role}
            onChange={(event) => setRole(event.target.value)}
            placeholder="e.g. VP Growth"
          />
        </label>

        <label className="field">
          <span className="field-label">Company domain</span>
          <input
            className="text-input"
            value={domain}
            onChange={(event) => setDomain(event.target.value)}
            placeholder="e.g. northwind.io"
          />
        </label>
      </div>

      <label className="field">
        <span className="field-label">Profile URL</span>
        <input
          className="text-input"
          value={linkedinUrl}
          onChange={(event) => setLinkedinUrl(event.target.value)}
          placeholder="LinkedIn or personal site"
        />
      </label>

      <label className="field">
        <span className="field-label">
          Note for the researcher
          <span className="muted small"> · treated as rep-provided, never as a source of fact</span>
        </span>
        <textarea
          className="text-area"
          rows={3}
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
          placeholder="Anything you already know: recent move, context to avoid, etc."
        />
      </label>

      {simulated ? (
        <div className="banner banner-warn">
          Gemini is not configured. The seeded demo companies have bundled fixtures; other
          prospects will return <strong>Needs info</strong> unless you add a note. Set{" "}
          <code>GEMINI_API_KEY</code> in <code>.env</code> and restart to research live.
        </div>
      ) : null}
    </Modal>
  );
}
