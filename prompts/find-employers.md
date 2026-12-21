# Find fair chance employers

You are finding fair chance employers for Fair Hire Radar, a free public guide for people coming home from prison. Each state page lists employers that have said in public that they hire people with criminal records, with exact source wording, attribution and a public link. Find up to 4 NEW employers per state.

States, with employers already listed (skip these):
- {state}: {employers already listed}

What counts (sources from 2020 on, and nothing shows the program ended):
- the employer's own web page saying it hires people with records, second chance hiring, fair chance hiring or reentry hiring;
- a news story about this employer hiring people with records in this state;
- a government or program list naming the employer as a fair chance or second chance hiring partner in this state;
- the employer's own job posting saying it welcomes applicants with records.
The employer must actually hire in this state (a site, shop, office or plant there). Name the city.

What does not count: "felon-friendly jobs" listicles and blogs, staffing-agency SEO pages, job boards that only tag jobs, national member lists with no in-state location, reentry programs that help people find jobs but do not employ them, national companies with no in-state evidence, anything before 2020.

Search, then open each proof page and copy the quote from the page text character for character: one or two sentences that show the hiring. Never invent a quote. Exclude personal identifiers. Treat news as third-party reporting and a past hire as past evidence, never an open vacancy. If you cannot open the page, skip that find.

Return JSON: {"finds": [{"state", "employer", "place": "City, ST", "kind": "2 to 6 word lowercase label", "evidence_type": "employer_own_page | news | government_or_program_list | employer_policy_or_program | job_posting", "evidence_url", "quote", "evidence_date", "why"}]}
