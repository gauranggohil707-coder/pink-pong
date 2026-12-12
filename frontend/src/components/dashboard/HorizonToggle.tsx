export type HorizonDays = 30 | 60 | 90;

interface HorizonToggleProps {
  value: HorizonDays;
  onChange: (days: HorizonDays) => void;
}

const OPTIONS: HorizonDays[] = [30, 60, 90];

export function HorizonToggle({ value, onChange }: HorizonToggleProps) {
  return (
    <div
      role="group"
      aria-label="Forecast horizon"
      className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm"
    >
      {OPTIONS.map((days) => {
        const active = value === days;
        return (
          <button
            key={days}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(days)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium tabular-nums transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-1 ${
              active
                ? "bg-indigo-600 text-white"
                : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            }`}
          >
            {days} days
          </button>
        );
      })}
    </div>
  );
}
