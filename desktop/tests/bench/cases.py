"""How sensible Inkling's corrections are: real sentences and what a careful human editor would leave or write.

Each case: (category, text, acceptable outputs). An empty list means "leave it exactly as it is".
Categories:
  casual    everyday messages: drafting rules must not fire (no "shall", no "thirty (30)")
  duty      contract obligations: "will/must" becomes "shall" only where a party is being bound
  noduty    contract sentences where "shall" would be wrong (conditions, policy, no party bound)
  grammar   the mistakes Grammarly-style checkers catch
  spelling  misspellings, including in legal vocabulary
  keep      correct legal English that must come through untouched
"""

CASES = [
    # ---- casual: leave it alone
    ("casual", "I will pay you back tomorrow.", []),
    ("casual", "We will keep you posted on the deal.", []),
    ("casual", "See you in 30 days, take care!", []),
    ("casual", "Can you send me the agreement by Friday?", []),
    ("casual", "The meeting will start at 5 today.", []),
    ("casual", "My rent is Rs 15000 a month, which is fine.", []),
    ("casual", "I must say the draft looks great.", []),
    ("casual", "You will love the new office.", []),
    ("casual", "Thanks, I will review it and get back to you.", []),
    ("casual", "We must catch up soon!", []),
    ("casual", "It will take about 2 weeks to finish.", []),
    ("casual", "Will you be at the hearing on Monday?", []),
    # ---- duty: a party is bound, so "shall"
    ("duty", "The Tenant will pay the rent on the 5th of every month.", ["The Tenant shall pay the rent on the 5th of every month."]),
    ("duty", "The Contractor must complete the work by 31 March 2027.", ["The Contractor shall complete the work by 31 March 2027."]),
    ("duty", "The Company will provide training and the Employee will attend it.", ["The Company shall provide training and the Employee shall attend it."]),
    ("duty", "The Parties will negotiate in good faith.", ["The Parties shall negotiate in good faith."]),
    ("duty", "The Licensee will not sublet the Premises.", ["The Licensee shall not sublet the Premises."]),
    ("duty", "The Seller, at its own cost, will repair any defect.", ["The Seller, at its own cost, shall repair any defect."]),
    ("duty", "The Borrower must maintain adequate insurance.", ["The Borrower shall maintain adequate insurance."]),
    ("duty", "The Consultant will treat all information as confidential.", ["The Consultant shall treat all information as confidential."]),
    ("duty", "Each Party must bear its own costs.", ["Each Party shall bear its own costs."]),
    ("duty", "The Distributor will promote the Products in the Territory.", ["The Distributor shall promote the Products in the Territory."]),
    # ---- noduty: "shall" would be wrong
    ("noduty", "This Agreement will terminate on 31 March 2027.", [], ),
    ("noduty", "The Seller will not be liable for indirect losses.", []),
    ("noduty", "If the Buyer will not pay, the Seller may cancel the order.", [], ),
    ("noduty", "Either Party may terminate this Agreement on notice.", []),
    ("noduty", "The term of this Agreement will be two (2) years.", []),
    ("noduty", "Interest will accrue at nine per cent (9%) per annum.", []),
    ("noduty", "The courts at Mumbai will have exclusive jurisdiction.", []),
    ("noduty", "Any notice will be deemed received on delivery.", []),
    # ---- grammar
    ("grammar", "The parties agrees to the terms.", ["The parties agree to the terms."]),
    ("grammar", "Each of the parties have signed the deed.", ["Each of the parties has signed the deed."]),
    ("grammar", "The tenant have paid the deposit.", ["The tenant has paid the deposit."]),
    ("grammar", "He don't agree with the terms.", ["He doesn't agree with the terms.", "He does not agree with the terms."]),
    ("grammar", "There is many issues in this draft.", ["There are many issues in this draft."]),
    ("grammar", "The documents was sent yesterday.", ["The documents were sent yesterday."]),
    ("grammar", "The goods has been delivered.", ["The goods have been delivered."]),
    ("grammar", "We was not informed about the hearing.", ["We were not informed about the hearing."]),
    ("grammar", "This are the final terms.", ["These are the final terms."]),
    ("grammar", "Their going to sign the lease tomorrow.", ["They're going to sign the lease tomorrow.", "They are going to sign the lease tomorrow."]),
    ("grammar", "Its a binding agreement.", ["It's a binding agreement.", "It is a binding agreement."]),
    ("grammar", "The lessee should of informed us.", ["The lessee should have informed us."]),
    ("grammar", "The amount is less then expected.", ["The amount is less than expected."]),
    ("grammar", "Whose going to draft the reply?", ["Who's going to draft the reply?", "Who is going to draft the reply?"]),
    ("grammar", "The contract was signed by both party.", ["The contract was signed by both parties."]),
    ("grammar", "He has went to court twice.", ["He has gone to court twice."]),
    ("grammar", "Neither the buyer nor the seller are liable.", ["Neither the buyer nor the seller is liable."]),
    ("grammar", "The landlord and the tenant has agreed.", ["The landlord and the tenant have agreed."]),
    ("grammar", "She recieved a notice from the bank.", ["She received a notice from the bank."]),
    ("grammar", "We received you're email this morning.", ["We received your email this morning."]),
    ("grammar", "This is a issue for the client.", ["This is an issue for the client."]),
    ("grammar", "Please could you advice me on this?", ["Please could you advise me on this?"]),
    ("grammar", "The the clause is unclear.", ["The clause is unclear."]),
    ("grammar", "I am agree with your view.", ["I agree with your view."]),
    ("grammar", "He did not signed the agreement.", ["He did not sign the agreement."]),
    ("grammar", "The bank have approved the loan.", ["The bank has approved the loan."]),
    ("grammar", "The company is been sued by a vendor.", ["The company is being sued by a vendor.", "The company has been sued by a vendor."]),
    ("grammar", "We discussed about the indemnity clause.", ["We discussed the indemnity clause."]),
    # ---- spelling
    ("spelling", "The agreemnt is binding on both sides.", ["The agreement is binding on both sides."]),
    ("spelling", "Please adress the notice to the registered office.", ["Please address the notice to the registered office."]),
    ("spelling", "The tenent shall maintain the flat.", ["The tenant shall maintain the flat."]),
    ("spelling", "This clause is definately unenforceable.", ["This clause is definitely unenforceable."]),
    ("spelling", "The indemnty survives termination.", ["The indemnity survives termination."]),
    ("spelling", "Send the documnets to the arbitrator.", ["Send the documents to the arbitrator."]),
    ("spelling", "The goverment notified the rules last week.", ["The government notified the rules last week."]),
    ("spelling", "Their was a breech of warranty.", ["There was a breach of warranty."]),
    # ---- keep: correct legal English, hands off
    ("keep", "The Licensee shall not sublet the Premises.", []),
    ("keep", "Time is of the essence of this Agreement.", []),
    ("keep", "The court held in Ramesh v Suresh that the deed was void ab initio.", []),
    ("keep", "Section 27 of the Indian Contract Act, 1872 applies to restraints of trade.", []),
    ("keep", "The arbitrator shall be appointed by mutual agreement of the Parties.", []),
    ("keep", "The Lessor hereby demises the Premises unto the Lessee.", []),
    ("keep", "Notwithstanding clause 7.2, the Licensor may enter in an emergency.", []),
    ("keep", "The obligations under this clause survive termination mutatis mutandis.", []),
    ("keep", "M/s Sharma & Sons Pvt Ltd, a company incorporated under the Companies Act, 2013.", []),
    ("keep", "The SEBI circular dated 3 May 2024 governs the disclosure.", []),
    ("keep", "The data fiduciary shall erase personal data under the DPDP Act, 2023.", []),
    ("keep", "Kindly revert with your comments on the draft.", []),
]
