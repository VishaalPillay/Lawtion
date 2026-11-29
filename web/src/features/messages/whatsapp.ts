/**
 * WhatsApp deep link (ARCHITECTURE §3). It only opens WhatsApp with the message ready: the
 * lawyer presses send there. LAWTION never sends anything itself.
 */
export function whatsappLink(phoneE164: string | null, text: string): string {
  const digits = phoneE164?.replace(/\D/g, "") ?? "";
  const query = `text=${encodeURIComponent(text)}`;
  return digits ? `https://wa.me/${digits}?${query}` : `https://wa.me/?${query}`;
}

/** "+919800000001" → "+91 98000 00001" for reading back to the lawyer. */
export function displayPhone(phoneE164: string): string {
  const m = /^\+91(\d{5})(\d{5})$/.exec(phoneE164);
  return m ? `+91 ${m[1]} ${m[2]}` : phoneE164;
}
