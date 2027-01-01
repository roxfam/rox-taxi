// Logo + company name, address, phone and email (matches the PDF letterhead).
export function CompanyLetterhead({ testid = "company-letterhead" }) {
  return (
    <div className="flex items-center gap-4" data-testid={testid}>
      <img src="/logo-white.webp" alt="Rox Taxi Service & Tours" className="h-20 w-20 sm:h-24 sm:w-24 object-contain shrink-0 print:hidden" data-testid={`${testid}-logo`} />
      <img src="/logo-gold.webp" alt="Rox Taxi Service & Tours" className="hidden print:block h-24 w-24 object-contain shrink-0" data-testid={`${testid}-print-logo`} />
      <div className="border-l border-[#D4A94A]/50 pl-4 text-xs leading-relaxed">
        <div className="font-bold tracking-[0.12em] text-sm">ROX TAXI SERVICE &amp; TOURS</div>
        <div className="text-[#D4A94A] italic text-[11px]">Airport transfers · Island tours · Rentals</div>
        <div className="opacity-75 mt-1">Nassau, New Providence, The Bahamas</div>
        <a href="tel:+12424322587" className="block opacity-75 hover:opacity-100 transition-opacity" data-testid={`${testid}-phone`}>Tel / WhatsApp +1 (242) 432-2587</a>
        <a href="mailto:hello@roxtaxi.com" className="block opacity-75 hover:opacity-100 transition-opacity" data-testid={`${testid}-email`}>hello@roxtaxi.com · roxtaxi.com</a>
      </div>
    </div>
  );
}
