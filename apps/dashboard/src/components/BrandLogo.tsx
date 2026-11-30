/** IT Code Lab mark: a transparent SVG double chevron, IT Code Lab Blue #38B6FF then Red #FF3131 (hand-drawn stand-in until the official SVG file is supplied). */
export function BrandLogo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" role="img" aria-label="IT Code Lab" xmlns="http://www.w3.org/2000/svg">
      <path d="M5 6l10 10L5 26" stroke="#38B6FF" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M16 6l10 10-10 10" stroke="#FF3131" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function BrandName() {
  return (
    <span className="flex items-center gap-2">
      <BrandLogo />
      <span className="text-[15px] font-semibold tracking-tight">IT Code Lab</span>
    </span>
  );
}
