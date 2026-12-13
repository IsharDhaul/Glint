"use client";

import * as RadixSelect from "@radix-ui/react-select";
import { EFFORT_LABEL, type Effort } from "@/lib/nebula/chat";
import { useNebulaChoice } from "@/lib/nebula/useChoice";

// The composer's two pickers (CHAT.md A4, C4): the model by Anthropic's name and the effort by
// Anthropic's levels, from GET /api/nebula/options. The last choice is kept per browser. Each
// button is as wide as its widest label, so changing the choice never moves anything beside it.
// Under the box, as Claude's are (WT-75): plain words, the model in ink and the effort quieter,
// with an outline only under the pointer or while open (the `ghost` utility). Radix Select's own
// behaviour and motion; none added.

function Picker<T extends string>({ label, value, onChange, options, quiet = false }: { label: string; value: T; onChange: (v: T) => void; options: readonly { value: T; label: string }[]; quiet?: boolean }) {
  return (
    <RadixSelect.Root value={value} onValueChange={(v) => onChange(v as T)}>
      <RadixSelect.Trigger
        aria-label={label}
        title={label}
        className={`ghost inline-flex h-9 items-center px-2.5 text-prose ${quiet ? "text-muted" : "text-ink"}`}
      >
        {/* Every label stacked in one cell, the unchosen ones invisible: the cell is the widest. */}
        <span className="grid text-left">
          {options.map((o) => (
            <span key={o.value} aria-hidden className="invisible col-start-1 row-start-1 whitespace-nowrap">
              {o.label}
            </span>
          ))}
          <span className="col-start-1 row-start-1 whitespace-nowrap">
            <RadixSelect.Value />
          </span>
        </span>
      </RadixSelect.Trigger>
      <RadixSelect.Portal>
        <RadixSelect.Content position="popper" sideOffset={6} className="z-50 min-w-(--radix-select-trigger-width) rounded-panel bg-raised p-1 shadow-lift">
          <RadixSelect.Viewport>
            {options.map((o) => (
              <RadixSelect.Item key={o.value} value={o.value} className="flex h-ctl cursor-default items-center rounded-control px-2.5 text-label text-ink-soft outline-none select-none data-highlighted:bg-dune data-highlighted:text-ink data-[state=checked]:text-ink">
                <RadixSelect.ItemText>{o.label}</RadixSelect.ItemText>
              </RadixSelect.Item>
            ))}
          </RadixSelect.Viewport>
        </RadixSelect.Content>
      </RadixSelect.Portal>
    </RadixSelect.Root>
  );
}

/** The two pickers, once the options are in. Until then (or without them) the room is kept empty. */
export function NebulaPickers() {
  const { options, choice, setChoice } = useNebulaChoice();
  const o = options.data;
  if (!o || !choice) return null;
  return (
    <>
      <Picker label="Model" value={choice.model} onChange={(model) => setChoice({ ...choice, model })} options={o.models.map((m) => ({ value: m.id, label: m.label }))} />
      <Picker<Effort> quiet label="Effort" value={choice.effort} onChange={(effort) => setChoice({ ...choice, effort })} options={o.efforts.map((e) => ({ value: e, label: EFFORT_LABEL[e] }))} />
    </>
  );
}
