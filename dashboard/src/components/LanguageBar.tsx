import type { Language } from "@/lib/api";
import { languageColor } from "@/lib/languageColors";

// Like GitHub, languages under this share are grouped together as "Other".
const OTHER_BELOW = 0.5;

export function LanguageBar({ languages }: { languages: Language[] }) {
  if (languages.length === 0) {
    return <p className="text-sm text-zinc-500">No code detected yet.</p>;
  }

  const main = languages.filter((l) => l.percent >= OTHER_BELOW);
  const otherPct = languages
    .filter((l) => l.percent < OTHER_BELOW)
    .reduce((sum, l) => sum + l.percent, 0);
  const items = [
    ...main.map((l) => ({ name: l.name, percent: l.percent, color: languageColor(l.name) })),
    ...(otherPct > 0
      ? [{ name: "Other", percent: Math.round(otherPct * 10) / 10, color: "#6e7681" }]
      : []),
  ];

  return (
    <div>
      <div
        className="flex h-2 w-full gap-0.5 overflow-hidden rounded-full"
        role="img"
        aria-label={items.map((i) => `${i.name} ${i.percent}%`).join(", ")}
      >
        {items.map((i) => (
          <span
            key={i.name}
            title={`${i.name} ${i.percent}%`}
            style={{ width: `${i.percent}%`, backgroundColor: i.color }}
            className="h-full min-w-0.5"
          />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-sm">
        {items.map((i) => (
          <li key={i.name} className="flex items-center gap-1.5">
            <span className="size-2.5 rounded-full" style={{ backgroundColor: i.color }} />
            <span className="font-medium text-zinc-200">{i.name}</span>
            <span className="text-zinc-500">{i.percent}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
