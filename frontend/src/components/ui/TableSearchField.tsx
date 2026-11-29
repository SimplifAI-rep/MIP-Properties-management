type TableSearchFieldProps = {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  label?: string;
  tip?: string;
};

/** Free-text search input used above Owners / Properties / Transactions tables. */
export function TableSearchField({
  value,
  onChange,
  placeholder = 'Search…',
  label = 'Search',
}: TableSearchFieldProps) {
  return (
    <label className="block min-w-0 text-sm">
      <span className="label-text">{label}</span>
      <input
        type="search"
        className="field"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck={false}
      />
    </label>
  );
}
