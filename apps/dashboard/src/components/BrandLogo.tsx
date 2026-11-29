/** IT Code Lab mark: a transparent SVG double chevron, Apple Blue then Precision Red. */
export function BrandLogo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" role="img" aria-label="IT Code Lab" xmlns="http://www.w3.org/2000/svg">
      <path d="M5 6l10 10L5 26" stroke="#0071E3" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M16 6l10 10-10 10" stroke="#E11D48" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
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
