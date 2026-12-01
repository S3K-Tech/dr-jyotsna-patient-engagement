import { formatQuarterLabel, timeOptions, type TimeOptionKind } from "../lib/appointmentTime";

export function QuarterHourSelect({
  id,
  label,
  value,
  onChange,
  invalid = false,
  kind = "any",
  durationMinutes,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  invalid?: boolean;
  kind?: TimeOptionKind;
  durationMinutes?: number;
}) {
  const options = timeOptions(value, kind, durationMinutes);
  return (
    <div>
      <label className="mb-1 block text-sm text-ink/70" htmlFor={id}>
        {label}
      </label>
      <select
        id={id}
        className={value ? "is-set" : ""}
        value={value}
        aria-invalid={invalid}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">Choose a time</option>
        {options.map((option) => (
          <option key={option} value={option}>
            {formatQuarterLabel(option)}
          </option>
        ))}
      </select>
    </div>
  );
}
