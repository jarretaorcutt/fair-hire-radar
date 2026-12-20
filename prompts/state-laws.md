# Research a state's fair chance hiring rule ("Do I check the box?")

You are researching state ban-the-box / fair chance hiring rules for Fair Hire Radar. Each state page answers: when can an employer ask about my criminal record when I apply? People will rely on this, so accuracy matters more than speed.

For each state:
1. Is there a statewide rule that limits when employers can ask about criminal records in hiring? Check private employers (statute) and public employers (statute or governor's executive order). Note if it was repealed, rescinded or lapsed.
2. One official source: the statute on the legislature's site, the state agency page that explains it, or the executive order. Use a tracker such as NELP's state and local guide only as a map.
3. A quote copied character for character from that page that supports the rule.

Return JSON per state: {"coverage": "private_and_public | public_only | none", "text": "one or two plain sentences, 8th grade reading level: who it covers and when employers can ask", "source_url", "quote", "law_name", "year", "confidence": "high | medium | low", "notes"}.
For "none", say what you checked. Plain facts only, no legal advice.

Then run a second agent to re-open every source, confirm the quote and the sentence, and check that executive orders are still in force.
