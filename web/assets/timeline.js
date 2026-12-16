'use strict';

// Offline checks only. Compare like units and skip clauses with competing
// deadlines. Calendar months need an actual start date to compare with days.
function timelineNotes(lines) {
  const periods = new Map();
  const units = {day: 1, week: 7, month: 1, year: 12};
  const unpaid = /unpaid|non-?payment|fails? to pay|overdue|not paid/i;
  const invoice = /\b(?:invoice|bill)\b/i;
  const due = /due date|when due|overdue/i;
  for (const [index, text] of lines.entries()) {
    for (const part of text.split(/(?<=[.;])\s+(?=[A-Z(“"])/)) {
      const durations = [...part.matchAll(/(?<![\w.,–-])(?:\((\d{1,4})\)|(\d{1,4}))\s+(?:calendar\s+)?(day|week|month|year)s?\b/gi)];
      if (durations.length !== 1) continue;
      const [match] = durations;
      const n = Number(match[1] || match[2]), unit = match[3].toLowerCase();
      if (!n) continue;
      if (match[1]) {
        const prefix = part.slice(0, match.index).trim().toLowerCase().replaceAll('-', ' ');
        const words = wordsIN(n).toLowerCase().replaceAll('-', ' ');
        if (prefix !== words && !prefix.endsWith(' ' + words)) continue;
      }
      const term = /\bterminat/i.test(part);
      const fromInvoice = invoice.test(part) && !due.test(part);
      let kind;
      if (term && /\b(cure[ds]?|remed(?:y|ied|ies))\b/i.test(part)) kind = 'cure';
      else if (term && unpaid.test(part)) kind = 'termination';
      else if (/\b(?:lock[- ]?in|minimum (?:term|period))\b/i.test(part)) {
        if (!term) kind = 'lock';
      } else if (term && /notice/i.test(part) && !/breach|default|insolven|subject to|after the/i.test(part)) kind = 'exit';
      else if (fromInvoice && /interest/i.test(part) && /unpaid|late|delay/i.test(part)) kind = 'interest';
      else if (fromInvoice && /suspend/i.test(part) && unpaid.test(part)) kind = 'suspension';
      else if (invoice.test(part) && /\b(?:pay|paid|payable|payment)\b.*\bwithin\b/i.test(part)) kind = 'payment';
      if (!kind) continue;
      const scale = /month|year/.test(unit) ? 'month' : 'day';
      const entry = {index, scale, count: n * units[unit], fromInvoice, part, label: n + ' ' + unit + (n === 1 ? '' : 's')};
      periods.set(kind, periods.has(kind) ? null : entry);
    }
  }
  const notes = [];
  function compare(first, second, title, severity) {
    const a = periods.get(first), b = periods.get(second);
    if (!a || !b || a.scale !== b.scale || a.count <= b.count) return;
    if (second === 'termination' && first === 'payment' && (!b.fromInvoice || /notice/i.test(b.part))) return;
    if (first === 'cure' && !/notice/i.test(b.part)) return;
    notes.push({index:b.index, match:b.part, id:'timeline-' + first + '-' + second, title, sev:severity,
      detail:`Paragraph ${a.index + 1} allows ${a.label}. Paragraph ${b.index + 1} uses ${b.label}. Check whether the periods start together and which takes priority.`});
  }
  compare('payment','suspension','Suspension may start before payment is due','risk');
  compare('payment','interest','Interest may start before payment is due','check');
  compare('payment','termination','Termination may precede the payment deadline','risk');
  compare('cure','termination','Termination may cut short the cure period','check');
  compare('lock','exit','Notice may end the agreement during the lock-in','risk');
  return notes;
}
