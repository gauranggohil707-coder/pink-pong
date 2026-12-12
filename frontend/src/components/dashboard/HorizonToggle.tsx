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
      className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1"
    >
      {OPTIONS.map((days) => {
        const active = value === days;
        return (
          <button
            key={days}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(days)}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold tabular-nums focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-1 ${
              active
                ? "bg-pink-600 text-white shadow-sm"
                : "text-slate-600 hover:bg-white hover:text-slate-900"
            }`}
          >
            {days} days
          </button>
        );
      })}
    </div>
  );
}
