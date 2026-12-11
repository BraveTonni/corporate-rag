type Props = {
  className?: string | undefined;
};

export function Mark({ className }: Props) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden className={className}>
      <path
        d="M11.5 6.5H6.5V25.5H11.5"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M20.5 6.5H25.5V25.5H20.5"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <rect x="13.5" y="13.5" width="5" height="5" rx="1" fill="currentColor" />
    </svg>
  );
}
