'use strict';
const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const store = {
  get(k, d) { try { const v = localStorage.getItem('inkling.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('inkling.' + k, JSON.stringify(v)); } catch (e) {} }
};
const GROUPS = {
  spelling: ['Spelling', 'Common misspellings of legal words'],
  grammar: ['Grammar', 'a/an, could of, its/it’s, their/there, shall pays → shall pay, and Harper’s grammar rules'],
  drafting: ['Drafting', '“shall” for duties, doublets, “said”, days’ notice'],
  plain: ['Plain English', 'prior to → before, in the event that → if'],
  numbers: ['Numbers', '30 days → thirty (30) days; 18% → eighteen per cent (18%)'],
  money: ['Money', 'Rs 150000 → INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only)'],
  dates: ['Dates', '01/04/2026 → 1 April 2026 (day first, Indian style)'],
  terms: ['Defined terms', 'the client → the Client once “Client” is defined'],
  typography: ['Typography', 'Curly quotes, spacing, capitals'],
  structure: ['Structure', 'Auto-numbering, headings, closing punctuation']
};
const state = {
  on: Object.assign(Object.fromEntries(Object.keys(GROUPS).map(k => [k, true])), store.get('groups', {})),
  ignore: new Set(store.get('ignore', [])),
  fixes: [], flags: [], flagSig: '', seenRisk: new Set(), terms: [], termRules: [],
  activeId: null, checklist: [], review: [], sweeping: false, restoring: false, flash: new Map()
};
let FXN = 0;

/* ---------- number words ---------- */
const ONES = ['zero','one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve','thirteen','fourteen','fifteen','sixteen','seventeen','eighteen','nineteen'];
const TENS = ['','','twenty','thirty','forty','fifty','sixty','seventy','eighty','ninety'];
const w99 = n => n < 20 ? ONES[n] : TENS[Math.floor(n / 10)] + (n % 10 ? '-' + ONES[n % 10] : '');
function w999(n, and = true) { const h = Math.floor(n / 100), r = n % 100, p = []; if (h) p.push(ONES[h] + ' hundred'); if (r) p.push((h && and ? 'and ' : '') + w99(r)); return p.join(' ') || 'zero'; }
function numWords(x) { const [i, d] = String(x).split('.'); let s = w999(parseInt(i, 10)); if (d) s += ' point ' + d.split('').map(c => ONES[+c]).join(' '); return s; }
const titleCase = s => s.replace(/(^|[\s-])([a-z])/g, (m, a, b) => a + b.toUpperCase());
function wordsIN(n) {
  if (n === 0) return 'zero';
  const out = []; const cr = Math.floor(n / 1e7); n %= 1e7;
  if (cr) out.push((cr > 999 ? wordsIN(cr) : w999(cr, false)) + ' crore');
  const lk = Math.floor(n / 1e5); n %= 1e5; if (lk) out.push(w99(lk) + ' lakh');
  const th = Math.floor(n / 1e3); n %= 1e3; if (th) out.push(w99(th) + ' thousand');
  if (n) out.push(w999(n, false));
  return out.join(' ');
}
function wordsWest(n) {
  if (n === 0) return 'zero';
  const out = [];
  for (const [v, name] of [[1e12, 'trillion'], [1e9, 'billion'], [1e6, 'million'], [1e3, 'thousand']]) { const q = Math.floor(n / v); if (q) { out.push(w999(q, false) + ' ' + name); n %= v; } }
  if (n) out.push(w999(n, false));
  return out.join(' ');
}
function fmtIN(n) { const s = String(n); if (s.length <= 3) return s; return s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',') + ',' + s.slice(-3); }
const fmtWest = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
function matchCase(src, t) {
  if (src.length > 1 && src === src.toUpperCase() && /[A-Z]/.test(src)) return t.toUpperCase();
  if (/^[A-Z]/.test(src)) return t.charAt(0).toUpperCase() + t.slice(1);
  return t;
}
function plural(t) { if (/[^aeiou]y$/i.test(t)) return t.slice(0, -1) + 'ies'; if (/s$/i.test(t)) return t; return t + 's'; }

/* ---------- auto-correct rules ---------- */
const RULES = [];
function rule(group, id, re, rep, why, quiet = false) { RULES.push({ group, id, re, rep, why, quiet }); }

const SPELL = {recieve:'receive',recieved:'received',recieving:'receiving',reciept:'receipt',reciepts:'receipts',recievable:'receivable',seperate:'separate',seperately:'separately',occured:'occurred',occurence:'occurrence',comission:'commission',commision:'commission',liason:'liaison',aggreement:'agreement',agreemnet:'agreement',agrement:'agreement',agreeement:'agreement',aggrement:'agreement',arbitation:'arbitration',arbitraion:'arbitration',arbritration:'arbitration',arbitator:'arbitrator',arbitrater:'arbitrator',jurisdication:'jurisdiction',juristiction:'jurisdiction',jurisdicton:'jurisdiction',priviledge:'privilege',privelege:'privilege',garantee:'guarantee',guarentee:'guarantee',gaurantee:'guarantee',indemnfy:'indemnify',indemify:'indemnify',indemnifiy:'indemnify',indeminity:'indemnity',indemnty:'indemnity',idemnity:'indemnity',confidentialty:'confidentiality',confidentality:'confidentiality',confidental:'confidential',confidencial:'confidential',termiante:'terminate',terminaton:'termination',teh:'the',adn:'and',shal:'shall',parites:'parties',partys:'parties',thier:'their',accross:'across',untill:'until',begining:'beginning',succesor:'successor',sucessor:'successor',successer:'successor',succesors:'successors',notwithstading:'notwithstanding',notwithstandng:'notwithstanding',nothwithstanding:'notwithstanding',herinafter:'hereinafter',hereinafer:'hereinafter',hereinfter:'hereinafter',herby:'hereby',therof:'thereof',wherby:'whereby',aquire:'acquire',accomodate:'accommodate',acommodate:'accommodate',calender:'calendar',existance:'existence',foriegn:'foreign',goverment:'government',goverened:'governed',govern:'govern',independant:'independent',maintainance:'maintenance',maintenence:'maintenance',neccessary:'necessary',necesary:'necessary',payed:'paid',posession:'possession',possesion:'possession',refered:'referred',relevent:'relevant',reimbursment:'reimbursement',renumeration:'remuneration',responsibilty:'responsibility',transfered:'transferred',warrenty:'warranty',waranty:'warranty',warrenties:'warranties',lisence:'licence',liabilty:'liability',liablity:'liability',obligaton:'obligation',perfomance:'performance',performence:'performance',commencment:'commencement',ammendment:'amendment',amendmant:'amendment',ammend:'amend',assigment:'assignment',asignment:'assignment',breech:'breach',consequental:'consequential',damges:'damages',entitiled:'entitled',procede:'proceed',proceedure:'procedure',severablity:'severability',subcontracter:'subcontractor',tennant:'tenant',installment:'instalment',installments:'instalments',upto:'up to',licenser:'licensor',licencor:'licensor',licencee:'licensee',lisensee:'licensee',neighboring:'neighbouring',neighbor:'neighbour',neighbors:'neighbours',neighborhood:'neighbourhood',behavior:'behaviour',favor:'favour',favorable:'favourable',labor:'labour',endeavor:'endeavour',endeavors:'endeavours',defense:'defence',offense:'offence',wittness:'witness',witnes:'witness',wheras:'whereas',wherease:'whereas',signitory:'signatory',signatary:'signatory',representive:'representative',represenative:'representative',beneficary:'beneficiary',benificiary:'beneficiary',consideraton:'consideration',adress:'address',buisness:'business',bussiness:'business',busines:'business',comittee:'committee',commitee:'committee',mortage:'mortgage',morgage:'mortgage',premisses:'premises',premesis:'premises',propery:'property',proprty:'property',supercede:'supersede',superceded:'superseded',supercedes:'supersedes',tribunel:'tribunal',writting:'writing',writen:'written',excercise:'exercise',excercised:'exercised',enforcable:'enforceable',unenforcable:'unenforceable',stampduty:'stamp duty',compensaton:'compensation',deposite:'deposit',occassion:'occasion',permision:'permission',reasonbale:'reasonable',resolutoin:'resolution'};
delete SPELL.govern;
rule('spelling', 'spell', new RegExp('\\b(' + Object.keys(SPELL).join('|') + ')\\b', 'gi'), m => matchCase(m, SPELL[m.toLowerCase()]), 'Spelling');

rule('spelling', 'proper', /\b(india|indian|rbi|sebi|gst|pan|cin|llp)\b/g, m => ({ india: 'India', indian: 'Indian' }[m] || m.toUpperCase()), 'Proper noun or acronym');
// spacing (quiet)
rule('typography', 'sp2', /([^\s]) {2,}(?=\S)/g, '$1 ', 'Extra spaces', true);
rule('typography', 'spp', /(\S) +([,;:!?])(?!\d)/g, '$1$2', 'Space before punctuation', true);
rule('typography', 'spc', /,(?=[A-Za-z(“"])/g, ', ', 'Space after comma', true);
rule('typography', 'spd', /([a-z]{2,})\.(?=[A-Z][a-z])/g, '$1. ', 'Space after full stop', true);
rule('typography', 'rep', /\b([A-Za-z]+)\s+\1\b/gi, (m, g) => /^(that|had)$/i.test(g[0]) ? m : g[0], 'Repeated word');
rule('typography', 'ie', /\b(i\.e|e\.g)(?![.\w])/gi, '$1.', 'Abbreviation needs its full stop');

/* ---------- understanding (ported from the desktop app's brain.py) ----------
   Each sentence is judged first: contract language gets drafting fixes, an everyday message gets spelling and grammar
   only. "will"/"must" become "shall" only where a party is bound (Kenneth Adams's duty test): not in if-clauses,
   questions, "will be …", or when the subject is the Agreement, a clause or anything else that isn't a party. */
const ROLE_SET = new Set(`party parties tenant tenants landlord landlords lessee lessees lessor lessors licensee licensees licensor
licensors client clients consultant consultants contractor contractors subcontractor company companies employee employees employer
employers borrower borrowers lender lenders buyer buyers seller sellers purchaser purchasers vendor vendors distributor distributors
supplier suppliers customer customers guarantor guarantors owner owners developer developers agent agents principal franchisee
franchisor investor investors promoter promoters shareholder shareholders director directors bank provider providers recipient
recipients discloser assignor assignee transferor transferee mortgagor mortgagee pledgor pledgee allottee allottees member members
partner partners trustee trustees beneficiary beneficiaries consignor consignee manufacturer operator user users subscriber subscribers`.split(/\s+/));
const LEGAL_MARK = /\b(this (agreement|deed|lease|contract|licence|license|mou|memorandum)|hereby|herein|hereof|hereto|thereof|therein|pursuant|notwithstanding|indemnif\w*|arbitrat\w*|clause \d|sub-clause|schedule [a-z0-9]|in witness whereof|whereas|shall|per annum|inr \d|governed by)\b/i;
const LEGAL_WORDS_RE = /\b(agreement|contract|deed|lease|licen[cs]e|clause|premises|rent|deposit|indemnit\w*|liabilit\w*|liable|arbitrat\w*|breach\w*|terminat\w*|void|voidable|consideration|covenant\w*|warrant\w*|obligation\w*|executed|stamp duty|registration|jurisdiction|dispute\w*|default|invoice\w*|instalment\w*|lock-in|notice period|force majeure|confidential\w*|non-compete|signed)\b/gi;
const AMOUNT = /(\b(rs\.?|inr|usd)\s?\d|₹\s?\d|\bwithin \d+ (business |working )?(days|months|weeks)\b|\d+ ?%)/i;
const CASUAL = /\b(i|i'm|i’m|me|my|we|we're|we’re|us|our|you|your|you're|you’re|thanks|thank you|pls|please|lol|hi|hey|hello|cheers|regards|kindly|asap|btw|ok|okay|tomorrow|tonight|today|says|told)\b|[!?]|:\)|:\(/gi;
const NOT_DUTIES = new Set('be accrue terminate expire apply continue survive remain lapse prevail govern constitute mean include become occur happen cease commence begin end vest rank bind benefit operate need like love want see know think feel seem'.split(' '));
const CONDITION = /\b(if|unless|where|when|whenever|until|before|after|once|provided|in case|whether)\b/i;
const DRAFT_GROUPS = new Set(['drafting', 'numbers', 'money', 'terms']);

function sentenceKind(s) {
  let score = 0;
  for (const w of s.match(/[A-Za-z][A-Za-z’'-]*/g) || []) if (ROLE_SET.has(w.toLowerCase())) score += /^[A-Z]/.test(w) ? 2 : 1;
  if (LEGAL_MARK.test(s)) score += 2;
  score += Math.min(3, (s.match(LEGAL_WORDS_RE) || []).length);
  if (AMOUNT.test(s)) score += 1;
  if (state.terms.some(t => t.length > 2 && new RegExp('\\b' + reEsc(t) + '\\b').test(s))) score += 2;
  score -= 2 * (s.match(CASUAL) || []).length;
  return score >= (state.docContract ? 1 : 2) ? 'contract' : 'casual';
}
function sentenceAt(whole, off) {
  let a = 0; const re = /(?<=[.!?;])[”’")]?\s+(?=[A-Z“"(0-9])/g; let m;
  while ((m = re.exec(whole))) {
    // "Mr. K. Ramesh", "M/s. Brightway Pvt. Ltd. and", "Flat No. 4B", "s. 27": not the end of a sentence
    if (/(?:\b(?:Mr|Mrs|Ms|Dr|Smt|Shri|Sh|Kum|Prof|Adv|Hon|Sr|Jr|St|M\/s|Pvt|Ltd|Co|Corp|Inc|No|Nos|Rs|Sec|s|ss|cl|art|para|viz|vs|v|i\.e|e\.g|etc|approx)|(?:^|[\s(])[A-Z])\.$/i.test(whole.slice(Math.max(0, m.index - 7), m.index)) && !/\betc\.$/i.test(whole.slice(Math.max(0, m.index - 5), m.index))) continue;
    if (m.index + m[0].length > off) return [a, m.index + m[0].length]; a = m.index + m[0].length;
  }
  return [a, whole.length];
}
function kindAt(whole, off) { const [a, b] = sentenceAt(whole, off); return sentenceKind(whole.slice(a, b)); }
function isDuty(whole, off, verb) {
  const [a, b] = sentenceAt(whole, off);
  if (whole.slice(a, b).trim().endsWith('?') || kindAt(whole, off) !== 'contract') return false;
  if (NOT_DUTIES.has(verb.toLowerCase())) return false;
  let clause = whole.slice(a, off).split(/;|\band\b(?=\s+(?:the|each|either|any|such|every)\s+[A-Z])/).pop();
  const c = clause.search(CONDITION);
  if (c >= 0 && !/,/.test(clause.slice(c))) return false;  // "If the Buyer will not pay": a condition, not a duty
  clause = clause.replace(/\([^)]*\)/g, ' ').replace(/,[^,]*,\s*$/, ' ');  // ", at its own cost," and (brackets)
  const words = clause.match(/[A-Za-z][A-Za-z’'-]*/g) || [];
  const head = words[words.length - 1] || '', low = head.toLowerCase();
  if (!head || ['i', 'we', 'you', 'it', 'they', 'he', 'she', 'that', 'which', 'who'].includes(low)) return false;
  if ((low === 'and' || low === 'or') && /\b(?:shall|will|must)\b/i.test(clause)) {
    const s = (clause.match(/([A-Za-z][A-Za-z’'-]*)\s+(?:shall|will|must)\b/i) || [])[1];
    return !!s && ROLE_SET.has(s.toLowerCase());
  }
  return ROLE_SET.has(low);  // a party ("the Tenant", "Each Party"), not the Agreement, a clause or the Goods
}

/* grammar rules that need no parser (the same as the desktop app's grammar.py) */
const AN_EXCEPT = /^(uni(?!nt|mp|nd|nf|nh|nv|ns|nc)|use|usu|usa|uti|ura|uro|eu|ewe|one|once|ubiq|uga|uk)/i, A_EXCEPT = /^(hour|honest|honou?r|heir|herb\b)/i;
const VERB_BASES = new Set(`pay repay refund discharge settle disclose provide deliver indemnify keep maintain perform ensure comply notify return
submit bear reimburse supply procure obtain execute sign register deposit transfer assign vacate hand use occupy permit allow give take make
carry hold remain continue cease stop commence begin start terminate renew extend inform intimate furnish issue raise invoice collect deduct
withhold account report record retain protect insure repair restore replace remove inspect access enter sublet charge apply accept reject
approve consent agree undertake represent warrant confirm acknowledge release waive exercise enforce defend cooperate assist attend complete
supervise manage operate employ engage appoint nominate act do have be get send receive accrue survive`.split(/\s+/));
rule('grammar', 'a-an', /(?<![(\w’'])\b(an?|An?)\s+(?![)])([A-Za-z][\w’'-]*)/g, (m, g, off, whole) => {
  const [art, nxt] = g; if (nxt.length > 1 && nxt === nxt.toUpperCase()) return m;
  if (art[0] === 'A') { const before = whole.slice(0, off).trimEnd(); if (before && !/[.!?:;“"(]$/.test(before)) return m; }
  const w = nxt.toLowerCase(); if (!/^[a-z]/.test(w)) return m;
  const an = /^[aeiou]/.test(w) ? !AN_EXCEPT.test(w) : A_EXCEPT.test(w);
  if ((art.toLowerCase() === 'an') === an) return m;
  return matchCase(art, an ? 'an' : 'a') + m.slice(art.length);
}, '“a” or “an” to match the sound that follows');
rule('grammar', 'modal-of', /\b(could|should|would|must|might|may)\s+of\b/gi, (m, g) => g[0] + ' have', '“could have”, not “could of”');
rule('grammar', 'its-own', /\bit[’']s\s+(own|behalf|obligations?|rights?|duties|terms|discretion|affiliates?|employees|subsidiar(?:y|ies)|successors|assigns|officers|directors|agents|business|property|assets|liabilit(?:y|ies)|sole)\b/gi, (m, g) => matchCase(m, 'its') + ' ' + g[0], '“its” (belonging to it) has no apostrophe');
rule('grammar', 'their-is', /\b([Tt])heir\s+(is|are|was|were|shall be|will be|may be|has been|have been)\b/g, (m, g) => g[0] + 'here ' + g[1], '“there is”, not “their is”');
rule('grammar', 'there-own', /\b([Tt])here\s+(own|respective|obligations|rights|duties|employees|behalf|successors)\b/g, (m, g) => g[0] + 'heir ' + g[1], '“their” (belonging to them)');
rule('grammar', 'modal-s', /\b(shall|will|may|must|can|should|would|could|might)\s+(not\s+)?([A-Za-z]{2,}s)\b/gi, (m, g) => {
  const lw = g[2].toLowerCase(); if (lw === 'has') return `${g[0]} ${g[1] || ''}${matchCase(g[2], 'have')}`;
  for (const base of [lw.endsWith('ies') ? lw.slice(0, -3) + 'y' : null, lw.endsWith('es') ? lw.slice(0, -2) : null, lw.slice(0, -1)])
    if (base && VERB_BASES.has(base)) return `${g[0]} ${g[1] || ''}${matchCase(g[2], base)}`;
  return m;
}, 'After “shall”, “may” and the like, the verb takes its plain form');
rule('grammar', 'i-cap', /(?<![\w(’'.-])i(?=\s|[’'](?:m|ve|ll|d)\b)/g, 'I', '“I” is always a capital');
rule('typography', 'nonhy', /\b([Nn]on|NON)-\s+(?=[A-Za-z])/g, '$1-', 'No space after the hyphen', true);
rule('grammar', 'byelaws', /\bbye\s+laws\b/gi, m => matchCase(m, 'bye-laws'), '“bye-laws”');
rule('grammar', 'afees', /\b([Aa]) fees\b/g, '$1 fee', '“a fee” (one fee)');
rule('grammar', 'back', /\b(refund(?:ed|s)?|return(?:ed|s)?|revert(?:ed|s)?|repa(?:y|id|ys))\s+back\b/gi, (m, g) => g[0], '“back” repeats the verb');
rule('grammar', 'ifany', /([a-z)])\s+if any(?=[.;)]|,|$)/g, '$1, if any', 'Commas around “if any”');
rule('grammar', 'hyph', /\b(interest|rent|cost|duty|tax|royalty|debt|risk)\s+free\b(?!\s+(?:of|from)\b)/gi, (m, g) => g[0] + '-free', 'Compound adjective: “interest-free”');
rule('spelling', 'licence', /\b(leave and|as|a|the|this|such|any|said|exclusive|non-exclusive|revocable|irrevocable|limited)\s+(license)\b(?!\s+(?:to|the|any|it|its|and|or)\b)|\b(license)(?=\s+(?:fees?|period|term|deed|agreement|basis)\b)/gi, (m, g) => g[1] ? g[0] + ' ' + matchCase(g[1], 'licence') : matchCase(g[2], 'licence'), 'Indian and British spelling: “licence” (the noun); “license” is the verb');
rule('grammar', 'accord-to', /\bin accordance to\b/gi, m => matchCase(m, 'in accordance with'), '“in accordance with”');
rule('grammar', 'pursuant-with', /\bpursuant with\b/gi, m => matchCase(m, 'pursuant to'), '“pursuant to”');
rule('grammar', 'regards-to', /\bwith regards to\b/gi, m => matchCase(m, 'with regard to'), '“with regard to”');
rule('grammar', 'irregardless', /\birregardless\b/gi, m => matchCase(m, 'regardless'), '“regardless”');
rule('grammar', 'comprised-of', /\b(is|are)\s+comprised\s+of\b/gi, (m, g) => g[0].toLowerCase() === 'is' ? 'comprises' : 'comprise', '“comprises” (the whole comprises its parts)');

/* subject-verb agreement without a parser: only the clear shapes, and never after an auxiliary (a question or an
   inversion), never on capitalised defined terms that look plural ("the Services is"), never on mass nouns */
const MASS = new Set('data information staff personnel police equipment news media series means species headquarters premises proceeds damages particulars arrears money evidence advice furniture machinery software consideration compensation'.split(' '));
const NOT_NOUN = new Set('more most other others same first last only few many such best least much less all both each some any no own one ones'.split(' '));
const AUX_BEFORE = /\b(do|does|did|will|shall|can|could|would|should|may|might|must|have|has|had|are|is|were|was|how|what|why|where|when|if)\s+$/i;
// a capitalised word counts only if it is a party ("the Parties"), never another defined term ("the Services is" stays)
const nounForm = w => /^[A-Z]/.test(w) ? (ROLE_SET.has(w.toLowerCase()) ? w.toLowerCase() : '') : w;
const isPluralNoun = w0 => { const w = nounForm(w0); return /^[a-z]{3,}s$/.test(w) && !/(ss|us|is|ous)$/.test(w) && !MASS.has(w) && !NOT_NOUN.has(w); };
const isSingularNoun = w0 => { const w = nounForm(w0); return /^[a-z]{2,}$/.test(w) && (!/s$/.test(w) || /ss$/.test(w)) && !MASS.has(w) && !NOT_NOUN.has(w) && !/(ly|ing|ed)$/.test(w); };
const TO_PLURAL = { is: 'are', was: 'were', has: 'have', does: 'do', "doesn't": "don't", 'doesn’t': 'don’t' };
const TO_SINGULAR = { are: 'is', were: 'was', have: 'has', do: 'does', "don't": "doesn't", 'don’t': 'doesn’t' };
const IN_PHRASE = /\b(of|for|in|to|from|with|under|by|on|at|about|between|among|during|after|before|within|without|against|over|through|per|into|upon|and|or|nor|than)\s+$/i;
// the noun right after "of", "during", "and" … is inside a phrase, not the subject ("the version of the terms is")
// "and"/"or" just before matters only when making a verb singular ("a contract for sale and a sale are" is right)
const okBefore = (whole, off, toSingular) => { const w = whole.slice(Math.max(0, off - 12), off);
  return !AUX_BEFORE.test(w) && !(toSingular ? IN_PHRASE : IN_PHRASE_NO_AND).test(w); };
const IN_PHRASE_NO_AND = new RegExp(IN_PHRASE.source.replace('|and|or|nor', ''), 'i');
rule('grammar', 'agree-pl', /\b(the|these|those|all|both|many|several|some|our|their|your|his|her|its|my|such)\s+([a-z]+)\s+((?:of|for|in|under|to|from|with)\s+(?:the|this|that|a|an|its|their|our|your)\s+[A-Za-z]+\s+)?(is|was|has|does|doesn['’]t)\b/gi,
  (m, g, off, whole) => isPluralNoun(g[1]) && okBefore(whole, off) ? m.slice(0, m.length - g[3].length) + matchCase(g[3], TO_PLURAL[g[3].toLowerCase()]) : m,
  'The verb must agree with its subject');
rule('grammar', 'agree-sg', /\b(the|this|that|a|an|each|every|either|neither|my|his|her|its|our|their|your|any)\s+([a-z]+)\s+(have|are|were|do|don['’]t)\b(?!\s+(?:you|we|they|i)\b)/gi,
  (m, g, off, whole) => isSingularNoun(g[1]) && okBefore(whole, off, true) && !/^(this|that)$/i.test(g[0])
    ? m.slice(0, m.length - g[2].length) + matchCase(g[2], TO_SINGULAR[g[2].toLowerCase()]) : m,
  'The verb must agree with its subject');
rule('grammar', 'agree-pl-verb', /\b(the|these|those|all|both|our|their|its|my|your)\s+([a-z]+)\s+([a-z]+(?:es|s))\b/gi, (m, g, off, whole) => {
  if (!isPluralNoun(g[1]) || !okBefore(whole, off)) return m;
  const v = g[2].toLowerCase();
  const base = [v.endsWith('ies') ? v.slice(0, -3) + 'y' : null, v.endsWith('es') ? v.slice(0, -2) : null, v.slice(0, -1)].find(x => x && VERB_BASES.has(x));
  return base ? m.slice(0, m.length - g[2].length) + matchCase(g[2], base) : m;
}, 'The verb must agree with its subject');
rule('grammar', 'agree-each-of', /\b(each|either|neither|one|every one) of (the|these|those|its|their|our|your|his|her)\s+([a-z]+)\s+(have|are|were|do)\b/gi,
  (m, g) => m.slice(0, m.length - g[3].length) + matchCase(g[3], TO_SINGULAR[g[3].toLowerCase()]), '“Each of …” takes a singular verb');
rule('grammar', 'agree-and', /\b(the|a|an|its|their|his|her|our|my|your)\s+([a-z]+)\s+and\s+(the|a|an|its|their|his|her|our|my|your)\s+([a-z]+)\s+(has|is|was|does)\b/gi,
  (m, g, off, whole) => okBefore(whole, off) ? m.slice(0, m.length - g[4].length) + matchCase(g[4], TO_PLURAL[g[4].toLowerCase()]) : m, 'Two subjects joined by “and” take a plural verb');
rule('grammar', 'agree-nor', /\b(neither|either)\s+(?:the\s+)?([a-z]+)\s+(nor|or)\s+(?:the\s+)?([a-z]+)\s+(are|were|have|do)\b/gi,
  (m, g) => isSingularNoun(g[3]) ? m.slice(0, m.length - g[4].length) + matchCase(g[4], TO_SINGULAR[g[4].toLowerCase()]) : m, 'With “neither … nor”, the verb agrees with the nearer subject');
rule('grammar', 'agree-there', /\b([Tt]here)\s+(is|was)\s+(many|several|various|numerous|few|two|three|four|five|multiple|some)\s+([a-z]+s)\b/g,
  (m, g) => isPluralNoun(g[3]) ? `${g[0]} ${matchCase(g[1], TO_PLURAL[g[1].toLowerCase()])} ${g[2]} ${g[3]}` : m, 'The verb agrees with what comes after “there”');
rule('grammar', 'agree-this', /\b(This|this|That|that)\s+(are|were)\s+(?=the|our|their|my|your|his|her|its|all)/g,
  (m, g) => matchCase(g[0], /^this$/i.test(g[0]) ? 'these' : 'those') + ' ' + g[1] + ' ', '“These” goes with a plural');
rule('grammar', 'both-plural', /\bboth\s+(party|side|case|copy|document|agreement|contract|tenant|landlord|director|witness|bank|company)\b(?!\s+and)/gi,
  (m, g) => 'both ' + matchCase(g[0], plural(g[0].toLowerCase()).replace(/ys$/, 'ies').replace(/sss$/, 'sses')), '“Both” takes a plural');
rule('grammar', 'your', /\byou['’]re\s+(?=(?:email|e-mail|letter|message|reply|request|account|name|address|number|client|agreement|draft|contract|office|team|comments?|documents?|details|order|payment|invoice|query|case|file|side|behalf|notice)\b)/gi,
  m => matchCase(m, 'your '), '“your” (belonging to you)');
rule('grammar', 'whos', /\b([Ww])hose\s+(?=(?:going|been|gone|got|not|coming|doing|responsible)\b)/g, (m, g) => g[0] + 'ho’s ', '“who’s” = who is');

// drafting
const DOUBLETS = [['null and void','void'],['each and every','each'],['any and all','all'],['by and between','between'],['unless and until','until'],['made and entered into','made'],['true and correct','accurate'],['save and except','except'],['first and foremost','first'],['over and above','in addition to'],['authorize and empower','authorise'],['aid and abet','help'],['made and executed','made'],['signed and executed','signed'],['entered into and executed','made']];
for (const [a, b] of DOUBLETS) rule('drafting', 'dbl-' + b, new RegExp('\\b' + a + '\\b', 'gi'), m => matchCase(m, b), `Legal doublet: “${b}” says it once`);
rule('drafting', 'said', /\b(the|this|that) said\b/gi, '$1', '“Said” as an adjective is archaic; “the” is enough');
const VERBS = 'pay|provide|deliver|indemnify|keep|maintain|perform|ensure|comply|notify|return|not|submit|bear|reimburse|furnish|execute|procure|refrain|use|obtain|give|make|remain|be responsible|be liable|hold|protect|observe|vacate|hand over|repair|allow|permit|supply|complete|treat|inform|cooperate|co-operate|assist|retain|deposit|transfer|sign|register|indemnify and|immediately|promptly';
rule('drafting', 'shall', /\b(will|must)\s+(not\s+)?([A-Za-z][a-z-]*)\b/gi, (m, g, off, whole) =>
  isDuty(whole, off, g[2]) ? matchCase(g[0], 'shall') + ' ' + (g[1] || '') + g[2] : m, 'Use “shall” for a party’s obligation');
rule('drafting', 'isreq', /\bis required to\b/gi, 'shall', 'Use “shall” for a party’s obligation');
rule('drafting', 'essence', /\btime is of essence\b/gi, m => matchCase(m, 'time is of the essence'), 'Standard phrase is “time is of the essence”');
rule('drafting', 'incl', /\bincluding,? but not limited to,?/gi, m => matchCase(m, 'including without limitation'), 'One consistent form for non-exhaustive lists');
rule('drafting', 'daysnotice', /\b(?:(one|a|1|\(1\))\s+)?(days?|months?|weeks?)[’']?\s+((?:prior |advance |written |prior written |advance written )?)notice\b/gi, (m, g) => {
  const one = g[0] ? g[0] + ' ' : '', unit = g[1].replace(/s$/i, '');
  if (!g[0] && !/s$/i.test(g[1])) return m;
  const out = one + (g[0] ? unit + '’s' : unit + 's’') + ' ' + g[2] + 'notice';
  return out.replace(/’/g, "'") === m.replace(/’/g, "'") ? m : out;
}, 'Possessive: “thirty days’ notice”, “one month’s notice”');
// A party's duty or permission written another way. partyBefore(): the word just before is a party ("the Licensee").
function partyBefore(whole, off) {
  const [a] = sentenceAt(whole, off);
  const clause = whole.slice(a, off).split(/[;,]/).pop().replace(/\([^)]*\)/g, ' ');
  const w = clause.match(/[A-Za-z][A-Za-z’'-]*/g) || [];
  return ROLE_SET.has((w[w.length - 1] || '').toLowerCase());
}
rule('drafting', 'havetoshall', /\b(shall|will|must)\s+have\s+to\b/gi, m => matchCase(m, 'shall'), '“shall” already imposes the duty; “have to” repeats it');
rule('drafting', 'knownas', /,?\s+(?:hereinafter\s+)?(?:known|described)\s+as\s+(?:the\s+)?["“]([A-Za-z][^"”]{0,40})["”]/g, (m, g) => ' (the “' + termCase(g[0].trim().replace(/^the\s+/i, '')) + '”)', 'Define a term in brackets: (the “Employer”)');
rule('typography', 'andvs', /^\s*and\s*\/\s*vs\.?\s*$/i, 'AND', 'Between the parties: “AND”');
rule('drafting', 'defnoquote', /\(\s*(?:[Hh]ereinafter|[Hh]ereafter|HEREINAFTER)\s+(?:to\s+be\s+)?(?:referred\s+to\s+as|called|known\s+as)\s+(?:the\s+)?([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,3})\s*\)/g, (m, g) => '(the “' + g[0] + '”)', 'Define a term in brackets and quotes: (the “First Party”)');
rule('drafting', 'expression', /\bwhich expression,?\s+(?:shall,?\s+)?unless repugnant to the context(?: or meaning thereof)?,?\s+(?:shall\s+)?means?\s+and\s+includes?\b/gi, m => matchCase(m, 'which expression shall, unless repugnant to the context, mean and include'), '“which expression shall, unless repugnant to the context, mean and include”');
rule('drafting', 'shri', /\b(Shri|Sri|SHRI)\.(?=\s)/g, '$1', '“Shri” is a title, not an abbreviation: no full stop');
rule('drafting', 'asondated', /\bas on dated\b/gi, 'as on', '“as on 31 March 2026”');
rule('drafting', 'dayofmonth', /\b(on|by|before|till|until|from)\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\s+day\s+of\s+(January|February|March|April|May|June|July|August|September|October|November|December)\b(?!,?\s+\d{4})/g, (m, g) => `${g[0]} ${+g[1]} ${g[2]}`, '“on 31 March”');
const ACT_YEARS = { 'Indian Partnership Act': 1932, 'Indian Contract Act': 1872, 'Transfer of Property Act': 1882, 'Registration Act': 1908, 'Indian Stamp Act': 1899, 'Specific Relief Act': 1963, 'Arbitration and Conciliation Act': 1996, 'Negotiable Instruments Act': 1881, 'Limitation Act': 1963, 'Information Technology Act': 2000, 'Consumer Protection Act': 2019, 'Indian Easements Act': 1882, 'Sale of Goods Act': 1930, 'Limited Liability Partnership Act': 2008, 'Payment of Gratuity Act': 1972, 'Industrial Disputes Act': 1947, 'Code of Civil Procedure': 1908, 'Digital Personal Data Protection Act': 2023, 'Copyright Act': 1957, 'Trade Marks Act': 1999, 'Patents Act': 1970 };
rule('drafting', 'actyear', new RegExp('\\b(' + Object.keys(ACT_YEARS).join('|') + ')\\b(?!,?\\s*\\d{4})(?!\\s*\\()(?!\\s*(?:s|ss|sec)\\.|\\s+sections?\\b|\\s+threshold)', 'g'), (m, g, off, whole) => /\bthe\s+$/i.test(whole.slice(Math.max(0, off - 5), off)) ? `${g[0]}, ${ACT_YEARS[g[0]]}` : m, 'Cite the Act with its year');
rule('drafting', 'hasto', /\b(?:has|have|is|are)\s+(?:to|bound\s+to|obliged\s+to|obligated\s+to)\s+(?!be\b)(?=[a-z])/gi, (m, g, off, whole) => partyBefore(whole, off) ? 'shall ' : m, 'Use “shall” for a party’s obligation');
rule('drafting', 'asper', /\bas per\b/gi, m => matchCase(m, 'in accordance with'), '“as per” is informal; “in accordance with” or “under”');
rule('drafting', 'lawsof', /\b(governed by|construed in accordance with|construed under|subject to)\s+laws\s+of\b/gi, (m, g) => g[0] + ' the laws of', '“the laws of India”');
rule('drafting', 'actcomma', /\b((?:[A-Z][A-Za-z-]+\s+){1,7}Act)\s+((?:18|19|20)\d\d)\b/g, '$1, $2', 'Indian statutes are cited with a comma: “Companies Act, 2013”');
rule('drafting', 'agreesto', /\b(?:hereby\s+)?(?:agrees|undertakes|covenants|binds itself|binds himself|binds herself)\s+to\s+(?!be\b)(?=[a-z])/gi, (m, g, off, whole) => partyBefore(whole, off) ? 'shall ' : m, 'Use “shall” for a party’s obligation, not “agrees to”');
rule('drafting', 'notallowed', /\b(?:is|are|shall)\s+not\s+(?:be\s+)?(?:allowed|permitted|entitled)\s+to\b/gi, (m, g, off, whole) => partyBefore(whole, off) ? 'shall not' : m, 'A prohibition on a party: “shall not”');
rule('drafting', 'canmay', /\b(?:(?:[Ee]ither|[Ee]ach|[Nn]either)\s+(?:party|Party)|[Tt]he\s+[A-Z][a-z]+)\s+can\s+(?!not\b|be\b|only\b)(?=[a-z])/g, (m, g, off, whole) => partyBefore(whole, off + m.length - 4) ? m.replace(/can\s+$/, 'may ') : m, 'Permission in a contract is “may”, not “can”');
const RESP = { paying: 'pay', bearing: 'bear', maintaining: 'maintain', providing: 'provide', obtaining: 'obtain', keeping: 'keep', repairing: 'repair', ensuring: 'ensure', making: 'make', supplying: 'supply', furnishing: 'furnish', complying: 'comply', reimbursing: 'reimburse' };
rule('drafting', 'respfor', new RegExp('\\bshall\\s+be\\s+(?:responsible|liable)\\s+(?:for|to)\\s+(' + Object.keys(RESP).concat(Object.values(RESP)).join('|') + ')\\b', 'gi'), (m, g) => 'shall ' + (RESP[g[0].toLowerCase()] || g[0].toLowerCase()), 'Say the duty directly: “shall pay”');
const SMALLW = new Set(['of', 'and', 'the', 'for', 'in', 'to', 'on', 'at', 'by']);
const termCase = t => t.split(/\s+/).map((w, i) => i && SMALLW.has(w.toLowerCase()) ? w.toLowerCase() : w[0].toUpperCase() + w.slice(1)).join(' ');
rule('drafting', 'hereinafter', /,?\s*\(?\s*(?:(?:hereinafter|hereafter)\s+)?(?:referred\s*(?:hereto\s*|hereinafter\s*)?(?:to\s+)?as|(?:to\s+be\s+)?called)\s+(?:the\s+)?(["“'‘])([A-Za-z][^"”'’]{0,40})["”'’](?:\s*\))?/gi, (m, g) => ' (the “' + termCase(g[1].trim().replace(/^the\s+/i, '')) + '”)', 'Define a term in brackets: (the “Licensor”)');
rule('drafting', 'incase', /\b(in case|in the event)\s+(?!of\b)(?=(?:the|a|an|any|either|such|it|there|he|she|they|we|you)\b)/gi, (m, g) => matchCase(g[0], 'if') + ' ', 'Plain English: “if”');
rule('drafting', 'ifthen', /\b(If|if|Where|Unless|unless)\b([^.;:]{8,}?)(,?)\s+then\s+(?=(?:the|a|an|either|each|any|such)\b)/g, (m, g) => g[0] + g[1] + ', ', 'No “then” after an “if” clause');
rule('drafting', 'splice', /,\s+(?=(?:the|each|either|neither)\s+([A-Za-z]+)\s+(?:shall|will|must|may)\b)/gi, (m, g, off, whole) => {
  if (!ROLE_SET.has(g[0].toLowerCase())) return m;
  const [a] = sentenceAt(whole, off), before = whole.slice(a, off).split(/[;:]/).pop();
  if (!/\b(?:shall|will|must|may)\b/i.test(before) || /^\s*(?:\d+[.)]?\s*)?(?:if|where|when|unless|provided|subject|in case|in the event|notwithstanding|on|upon|after|before|until|once)\b/i.test(before) || /\b(?:and|or|but)\s*$/i.test(before)) return m;
  return '; ';
}, 'Two complete clauses: join them with a semicolon');
rule('drafting', 'hereto', /\b(parties|party|Parties|Party|partners|Partners|signatories)\s+here\s+to\b/g, '$1 hereto', '“hereto” is one word');
rule('drafting', 'agreesthat', /\b(?:hereby\s+)?(?:agrees|undertakes|covenants)\s+that\s+(?:he|she|it|they)\s+(?:will|shall)\b/gi, (m, g, off, whole) => partyBefore(whole, off) ? 'shall' : m, 'Use “shall” for a party’s obligation');
rule('drafting', 'saidx', /\b(and|that|which|then|where|if|of|to|in|by|for|with|from|on|at|such) said (?=(?:appraisal|article|part|amount|premises|property|agreement|deed|clause|period|sum|party|notice|payment|land|flat|goods|vehicle|loan|deposit|shares?|documents?|order|account|employee|employer|salary|services?)\b)/g, '$1 the ', '“Said” as an adjective is archaic; “the” is enough');
rule('drafting', 'thatopen', /^(\s*)That\s+(?=(?:the|all|each|every|any|no|if|in|on|with|notwithstanding|interest|subject|such|neither|either)\b)(\w)/, (m, g) => g[0] + g[1].toUpperCase(), 'A clause states the term directly; the opening “That” is a leftover from old deeds');
rule('drafting', 'presents', /\b(?:these|the said) presents\b/gi, () => state.terms.includes('Agreement') || !state.terms.length ? 'this Agreement' : 'this Deed', '“these presents” is archaic: “this Agreement”');
rule('drafting', 'vide', /\bvide\s+(?=(?:his|her|its|their|our|your|the|a|an|letter|cheque|order|notification|e-?mail|reply|demand|resolution|receipt|invoice|No\.?)\b)/gi, m => matchCase(m, 'by '), '“vide” is jargon: “by letter dated …”');
rule('drafting', 'bothparties', /\bboth\s+the\s+(parties)\b/gi, (m, g) => 'both ' + g[0], '“both parties”');
rule('drafting', 'thisday', /\b(?:(on|from|of|until|till|before|after|by|dated|w\.e\.f\.|with effect from)\s+)?(?:this|the)\s+(\d{1,2})(?:st|nd|rd|th)?\s+day\s+of\s+(January|February|March|April|May|June|July|August|September|October|November|December),?\s+(\d{4})\b/gi, (m, g) => {
  const date = calendarDate(g[1], MONTHS.findIndex(name => name.toLowerCase() === g[2].toLowerCase()) + 1, g[3]);
  return date && `${g[0] || 'on'} ${date}`;
}, 'Date: “on 1 August 2026”');
rule('drafting', 'periodof', /\b(for|of) a (period|term) (?=\d{1,3}\s+(?:days?|weeks?|months?|years?)\b)/gi, (m, g) => `${g[0]} a ${g[1]} of `, '“a period of 11 months”');
rule('drafting', 'present', /\bthis present (agreement|deed|lease)\b/gi, (m, g) => 'this ' + g[0], '“this Agreement”; “present” adds nothing');
rule('drafting', 'onthisdate', /\bon this (?=\d{1,2}[\/.-]\d{1,2}[\/.-]\d{4}\b|\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\b)/g, 'on ', '“on 1 April 2026”, not “on this 1 April 2026”');
rule('drafting', 'eachmonth', /\b(on or before|by|before|not later than) (?:the\s+)?(\d{1,2})(st|nd|rd|th)?\s+(?:day\s+)?of\s+(?:every|each)\s+(calendar\s+)?month\b/gi, (m, g) => { const [pre, num, suf, cal] = g; const n = +num, sfx = suf || ([, 'st', 'nd', 'rd'][n % 100 > 10 && n % 100 < 14 ? 0 : n % 10] || 'th'); return `${pre} the ${n}${sfx} day of each ${cal || ''}month`; }, 'Exact due day: “the 5th day of each month”');
rule('drafting', 'exclcourts', /\bsubject to the jurisdiction of (?:the\s+)?courts? (?:at|in|of) ([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)?) only\b/g, (m, g) => `subject to the exclusive jurisdiction of the courts at ${g[0]}`, '“exclusive jurisdiction” says what “only” means');

// plain English
rule('plain', 'wef', /\bw\.\s?e\.\s?f\.?(?=\s)/gi, 'with effect from', 'Write “w.e.f.” out');
const PLAIN = [['in the event that','if'],['prior to','before'],['subsequent to','after'],['in order to','to'],['at this point in time','now'],['for the duration of','during'],['with effect from','from'],['in lieu of','instead of'],['by virtue of','under']];
for (const [a, b] of PLAIN) rule('plain', 'pl-' + b, new RegExp('\\b' + a + '\\b' + (a === 'in lieu of' ? '(?!\\s+(?:of\\s+)?notice\\b)' : ''), 'gi'), m => matchCase(m, b), `Plain English: “${b}”`);
// "shall be entitled to terminate" -> "may terminate", but not "shall be entitled to eighteen days' leave"
rule('plain', 'pl-may', /\bshall\s+(?:have\s+the\s+right|be\s+entitled)\s+to\s+(?=([a-z0-9]+)\b)/gi, (m, g) => /^(?:a|an|the|any|all|its|his|her|their|our|such|this|that|these|those|no|each|every|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|sixty|ninety|\d+|interest|leave|notice|payment|compensation|relief|possession|credit|damages|costs|benefits?|bonus|salary|remuneration|reimbursement|refund|[a-z]+(?:tion|ment|ance|ence|ity|ness|ship|age)|[a-z]*[^s]s)$/.test(g[0]) ? m : matchCase(m.slice(0, 1), 'may') + ' ', 'Plain English: “may”');

// numbers
const UNIT = '(business days?|working days?|calendar days?|days?|weeks?|months?|years?|hours?|minutes?)';
rule('numbers', 'num', new RegExp('(?<![(\\d,.₹$\\/-])\\b(\\d{1,3})\\s+' + UNIT + '\\b', 'gi'), (m, g, off, whole) => { const n = +g[0]; if (/\baged\s+(?:about\s+)?$/i.test(whole.slice(Math.max(0, off - 14), off))) return m; return `${numWords(n)} (${n}) ${g[1]}`; }, 'Write numbers in words and figures');
rule('numbers', 'pct', /(?<![(\d.])\b(\d{1,3}(?:\.\d{1,2})?)\s?(%|percent\b|per cent\b)(?!\))/gi, (m, g) => `${numWords(g[0])} per cent (${g[0]}%)`, 'Write percentages in words and figures');

// money
function moneyOK(whole, off, len, ctx) { if (!ctx.typing) return true; const rest = whole.slice(off + len); return /^(\s*[.,;:)]|\s+\S)/.test(rest); }
rule('money', 'inr', /(?:\b(?:Rs\.?|INR|Rupees)|₹)\s?(\d[\d,]*(?:\.\d{1,2})?)(?![\d,]|\.\d)(?:\s?\/-|\s?-\/)?(?:\s*(lakhs?|lacs?|crores?)\b)?(?!\s*\((?:Indian|Rupees))/gi, (m, g, off, whole, ctx) => {
  if (!moneyOK(whole, off, m.length, ctx)) return m;
  let v = parseFloat(g[0].replace(/,/g, '')); if (!isFinite(v)) return m;
  if (g[1]) v *= /^cr/i.test(g[1]) ? 1e7 : 1e5;
  v = Math.round(v * 100) / 100; const rs = Math.floor(v), ps = Math.round((v - rs) * 100);
  if (rs > 1e13) return m;
  let words = 'Indian Rupees ' + titleCase(wordsIN(rs)); if (ps) words += ' and ' + titleCase(w99(ps)) + ' Paise';
  return `INR ${fmtIN(rs)}${ps ? '.' + String(ps).padStart(2, '0') : ''} (${words} only)`;
}, 'Indian amounts: INR, lakh grouping, and the sum in words');
rule('money', 'inwords', /(\((?:Indian Rupees|US Dollars)[^)]*\))\s*\((?:in words\s*:?\s*)?(?:rupees|rs\.?|inr|us dollars|dollars)\b[^)]*\)/gi, '$1', 'The amount in words is already there');
rule('money', 'usd', /(?:\bUSD|\bUS\$|\$)\s?(\d[\d,]*(?:\.\d{1,2})?)(?![\d,]|\.\d)(?:\s*(million|thousand|k)\b)?(?!\s*\((?:US|United))/gi, (m, g, off, whole, ctx) => {
  if (!moneyOK(whole, off, m.length, ctx)) return m;
  let v = parseFloat(g[0].replace(/,/g, '')); if (!isFinite(v)) return m;
  if (g[1]) v *= /^m/i.test(g[1]) ? 1e6 : 1e3;
  v = Math.round(v * 100) / 100; const d = Math.floor(v), c = Math.round((v - d) * 100);
  let words = 'US Dollars ' + titleCase(wordsWest(d)); if (c) words += ' and ' + titleCase(w99(c)) + ' Cents';
  return `USD ${fmtWest(d)}${c ? '.' + String(c).padStart(2, '0') : ''} (${words} only)`;
}, 'Amounts in figures and words');

// A spelling change must never make an impossible calendar date look verified.
function calendarDate(day, month, year) {
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const limit = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
  return +year > 0 && day >= 1 && day <= limit ? `${+day} ${MONTHS[month - 1]} ${year}` : null;
}
rule('dates', 'dmy', /\b(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})\b/g, (m, g) => { const d = +g[0], mo = +g[1]; return calendarDate(d, mo, g[2]); }, 'Spelled-out date, read day first. Undo if you meant month/day');
rule('dates', 'dmon', /\b(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.?,?\s+(\d{4})\b/gi, (m, g) => { const i = ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'].indexOf(g[1].slice(0, 3).toLowerCase()); return calendarDate(g[0], i + 1, g[2]); }, 'Full month name');
rule('dates', 'mdy', /\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b/g, (m, g) => calendarDate(g[1], MONTHS.indexOf(g[0]) + 1, g[2]), 'Day-first date');

// terms are inserted dynamically here (see buildTerms)

// quotes and capitals (quiet / late)
rule('typography', 'q1', /(^|[\s(\[{—–\-\/])"/g, '$1“', 'Curly quotes', true);
rule('typography', 'q2', /"/g, '”', 'Curly quotes', true);
rule('typography', 'a1', /(\w)'(\w)/g, '$1’$2', 'Apostrophe', true);
rule('typography', 'a2', /(^|[\s(\[{])'/g, '$1‘', 'Quotes', true);
rule('typography', 'a3', /'/g, '’', 'Quotes', true);
const ABBR = new Set(['i.e','e.g','viz','etc','no','nos','rs','sr','cl','s','ss','art','vs','v','co','ltd','pvt','inc','u/s','para','sec','w.e.f','p.a','approx','dr','mr','mrs','ms','smt','shri','st','sq','ft','m/s']);
rule('typography', 'cap', /([.?!][”’)]?\s+)([a-z])/g, (m, g, off, whole) => {
  const tok = ((whole.slice(0, off).match(/(\S+)$/) || ['', ''])[1]).toLowerCase().replace(/^[(“"‘']+/, '');
  if (ABBR.has(tok) || /^[a-z]$/.test(tok) || /\d$/.test(tok)) return m;
  return g[0] + g[1].toUpperCase();
}, 'Capital letter to start a sentence');

const TERM_AT = RULES.findIndex(r => r.id === 'q1');
function activeRules() { const a = RULES.slice(0, TERM_AT), b = RULES.slice(TERM_AT); return a.concat(state.termRules, b); }

function applyRules(str, fixes, ctx) {
  for (const r of activeRules()) {
    if (!state.on[r.group]) continue;
    r.re.lastIndex = 0;
    str = str.replace(r.re, function () {
      const a = [...arguments];
      const tail = typeof a[a.length - 1] === 'object' && a[a.length - 1] !== null ? 3 : 2;
      const m = a[0], off = a[a.length - tail], whole = a[a.length - tail + 1], g = a.slice(1, a.length - tail);
      if (DRAFT_GROUPS.has(r.group) && r.id !== 'shall' && kindAt(whole, off) === 'casual') return m;  // an everyday message
      const out = typeof r.rep === 'function' ? r.rep(m, g, off, whole, ctx) : r.rep.replace(/\$(\d)/g, (_, i) => g[i - 1] ?? '');
      if (out == null || out === m) return m;
      const key = r.id + '|' + m.trim().toLowerCase();
      if (state.ignore.has(key)) return m;
      if (!r.quiet) fixes.push({ ruleId: r.id, group: r.group, before: m.trim(), after: out.trim(), why: r.why, key });
      return out;
    });
  }
  return str;
}
