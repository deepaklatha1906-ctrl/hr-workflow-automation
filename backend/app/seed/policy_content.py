"""Source text for the demo HR policy PDFs.

The PDFs are generated locally with ReportLab and ingested into Chroma. The
text is intentionally explicit about numbers, timelines and approval owners so
retrieval questions have verifiable answers to cite.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PolicySection:
    heading: str
    paragraphs: tuple[str, ...] = field(default_factory=tuple)
    bullets: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class PolicyDocument:
    file_name: str
    title: str
    version: str
    owner: str
    effective_date: str
    sections: tuple[PolicySection, ...]


POLICY_DOCUMENTS: tuple[PolicyDocument, ...] = (
    PolicyDocument(
        file_name="leave-policy.pdf",
        title="Leave and Attendance Policy",
        version="3.2",
        owner="Human Resources",
        effective_date="1 January 2026",
        sections=(
            PolicySection(
                heading="1. Purpose and scope",
                paragraphs=(
                    "This policy explains the leave types, entitlements, notice "
                    "requirements and attendance rules for all permanent employees "
                    "of the company. It applies to employees in India and to "
                    "employees on probation unless a section says otherwise.",
                    "Managers and HR are jointly responsible for applying this "
                    "policy consistently. Every leave request must be recorded in "
                    "the HR workflow system before the employee takes leave.",
                ),
            ),
            PolicySection(
                heading="2. Leave types and annual entitlement",
                paragraphs=(
                    "Permanent employees receive the following paid leave each "
                    "calendar year. Entitlements are prorated for employees who "
                    "join or leave during the year.",
                ),
                bullets=(
                    "Casual leave (CL): 12 working days per year for short personal matters.",
                    "Sick leave (SL): 10 working days per year for illness or medical appointments.",
                    "Earned leave (EL): 15 working days per year, accrued monthly, for planned time off.",
                    "Maternity leave: 26 weeks of paid leave for eligible employees, as required by law.",
                    "Paternity leave: 10 working days within 90 days of the child's birth or adoption.",
                    "Bereavement leave: 5 working days for the death of an immediate family member.",
                    "Compensatory off: one day for each approved weekend or public-holiday workday.",
                ),
            ),
            PolicySection(
                heading="3. Notice periods and approval",
                paragraphs=(
                    "All leave must be requested in advance except for sudden "
                    "illness or an emergency. The HR workflow system routes every "
                    "request to the reporting manager and then to HR for a final "
                    "decision. A request is not approved until the HR approval gate "
                    "records a decision.",
                ),
                bullets=(
                    "Casual leave: at least 2 working days of notice.",
                    "Earned leave of 1 to 3 days: at least 7 calendar days of notice.",
                    "Earned leave of more than 3 days: at least 14 calendar days of notice.",
                    "Sick leave: inform the manager before the shift starts, and submit a medical certificate for absences longer than 2 days.",
                    "Emergency leave: notify the manager and HR on the same day; documentation may follow within 2 working days.",
                ),
            ),
            PolicySection(
                heading="4. Balance checks and overlapping requests",
                paragraphs=(
                    "HR checks that the employee has enough remaining balance in "
                    "the relevant leave type for the requested year. A request that "
                    "exceeds the available balance is rejected unless HR explicitly "
                    "approves an advance or unpaid leave.",
                    "The system blocks overlapping pending or approved leave for the "
                    "same employee. Adjacent requests that overlap by even one day "
                    "must be combined into a single request.",
                ),
            ),
            PolicySection(
                heading="5. Attendance, working hours and late marks",
                paragraphs=(
                    "The standard working day is 9:30 AM to 6:30 PM with a 60-minute "
                    "break. Employees may start up to 15 minutes late without a late "
                    "mark. Three late marks in a calendar month require a written "
                    "explanation to the reporting manager.",
                    "Approved leave is recorded in attendance as on_leave. A rejected "
                    "leave request does not change attendance. Unapproved absence is "
                    "recorded as absent and may lead to disciplinary action.",
                ),
            ),
            PolicySection(
                heading="6. Carry-forward, encashment and separation",
                paragraphs=(
                    "Up to 5 unused earned leave days may be carried into the next "
                    "calendar year. Casual and sick leave do not carry forward. "
                    "Carried-forward earned leave must be used by 31 March.",
                    "Earned leave encashment is available only at separation, for a "
                    "maximum of 30 accrued days. Employees must complete the leave "
                    "clearance step during offboarding.",
                ),
            ),
            PolicySection(
                heading="7. Probation and notice",
                paragraphs=(
                    "Employees on probation accrue leave monthly but may use casual "
                    "or sick leave only after their manager approves the request. "
                    "Earned leave may be used during probation only in exceptional "
                    "circumstances approved by HR.",
                    "Leave does not extend a notice period unless HR approves the "
                    "extension in writing. Unapproved leave during notice may be "
                    "treated as absence without leave.",
                ),
            ),
            PolicySection(
                heading="8. Questions and support",
                paragraphs=(
                    "Questions about balances, accruals or attendance should be "
                    "raised with the HR helpdesk. Payroll deductions related to "
                    "unpaid leave are explained in the monthly payslip.",
                ),
            ),
        ),
    ),
    PolicyDocument(
        file_name="code-of-conduct.pdf",
        title="Code of Conduct",
        version="2.4",
        owner="Human Resources and Legal",
        effective_date="1 January 2026",
        sections=(
            PolicySection(
                heading="1. Purpose",
                paragraphs=(
                    "This code sets the minimum standards of professional behaviour "
                    "expected from every employee, contractor and intern. It supports "
                    "a safe, respectful and ethical workplace and applies whenever an "
                    "employee represents the company.",
                ),
            ),
            PolicySection(
                heading="2. Respectful workplace",
                paragraphs=(
                    "Employees must treat colleagues, candidates, customers and "
                    "partners with dignity and respect. Harassment, discrimination, "
                    "bullying, threats and retaliation are prohibited. This includes "
                    "unwelcome comments about a person's body, gender, caste, religion, "
                    "disability, age or sexual orientation.",
                    "Disagreements should be handled professionally. Raising a concern "
                    "in good faith is never a reason for retaliation.",
                ),
            ),
            PolicySection(
                heading="3. Conflicts of interest",
                paragraphs=(
                    "Employees must avoid situations where personal interests conflict "
                    "or appear to conflict with the company's interests. Examples "
                    "include hiring a relative without disclosure, owning a material "
                    "interest in a supplier, or running a competing business.",
                    "Employees must disclose a potential conflict to their manager and "
                    "HR before participating in the related decision. HR may remove "
                    "the employee from the decision or require additional safeguards.",
                ),
            ),
            PolicySection(
                heading="4. Gifts and hospitality",
                paragraphs=(
                    "Employees may accept modest gifts or hospitality only when they "
                    "are customary, infrequent and cannot influence a business "
                    "decision. The combined value from one source must not exceed "
                    "INR 5,000 in a financial year.",
                    "Cash, gift cards, loans and travel are never acceptable. Any gift "
                    "above the threshold must be disclosed to HR and either returned "
                    "or donated.",
                ),
            ),
            PolicySection(
                heading="5. Confidentiality and data protection",
                paragraphs=(
                    "Employee, candidate and customer data is confidential. Employees "
                    "may access only the data needed for their role and must not share "
                    "it with unauthorised people. Personal data must be stored in "
                    "approved systems, never in personal email or unencrypted devices.",
                    "A suspected data breach must be reported to the security team and "
                    "HR within 24 hours. HR records are retained according to the "
                    "company retention schedule and applicable law.",
                ),
            ),
            PolicySection(
                heading="6. Company assets and social media",
                paragraphs=(
                    "Company laptops, phones, accounts and software are provided for "
                    "business use. Limited personal use is permitted if it is lawful, "
                    "does not affect performance and does not create security risk.",
                    "Employees must not post confidential information, internal "
                    "documents or identifiable employee data on social media. Personal "
                    "opinions must not be presented as company statements.",
                ),
            ),
            PolicySection(
                heading="7. Disciplinary process",
                paragraphs=(
                    "A suspected breach is reviewed by HR and the relevant manager. "
                    "Depending on severity, the outcome may be coaching, a written "
                    "warning, a performance improvement plan, suspension or termination. "
                    "Serious misconduct may lead to immediate suspension pending an "
                    "investigation.",
                    "Employees receive an opportunity to explain their side before a "
                    "final decision. Retaliation against a person who reports a "
                    "concern is itself misconduct.",
                ),
            ),
            PolicySection(
                heading="8. Raising a concern",
                paragraphs=(
                    "Concerns about conduct should be raised with the manager, HR or "
                    "the grievance channel. Concerns about sexual harassment must be "
                    "raised under the POSH policy and are handled by the Internal "
                    "Committee.",
                ),
            ),
        ),
    ),
    PolicyDocument(
        file_name="grievance-policy.pdf",
        title="Grievance Redressal Policy",
        version="2.1",
        owner="Human Resources",
        effective_date="1 January 2026",
        sections=(
            PolicySection(
                heading="1. Purpose and scope",
                paragraphs=(
                    "This policy provides a fair, confidential and timely process for "
                    "employees to raise workplace grievances. It covers disagreements "
                    "about treatment, working conditions, manager behaviour, "
                    "compensation, leave decisions and alleged policy violations.",
                    "The policy does not replace the POSH policy. Sexual harassment "
                    "complaints must be handled by the Internal Committee under the "
                    "POSH policy.",
                ),
            ),
            PolicySection(
                heading="2. Principles",
                bullets=(
                    "Every grievance is treated seriously and without discrimination.",
                    "The employee may raise a concern without fear of retaliation.",
                    "Information is shared only with people who need it for the review.",
                    "The employee receives updates at each stage.",
                    "A grievance may be withdrawn by the employee at any time.",
                ),
            ),
            PolicySection(
                heading="3. How to raise a grievance",
                paragraphs=(
                    "Employees should first try to resolve a low-severity concern "
                    "informally with the manager. If that is not appropriate or does "
                    "not resolve the issue, the employee may submit a formal grievance "
                    "through the HR helpdesk or the employee relations channel.",
                    "A formal grievance should describe what happened, when it "
                    "happened, who was involved and the outcome the employee is "
                    "seeking. Supporting documents may be attached.",
                ),
            ),
            PolicySection(
                heading="4. Severity levels and routing",
                paragraphs=(
                    "HR classifies each grievance so the response matches the risk. "
                    "The classification is recorded in the ticket and can be reviewed "
                    "by HR.",
                ),
                bullets=(
                    "Low: a policy question, a minor workplace inconvenience or a request for information. HR may answer directly using the relevant policy.",
                    "Medium: an unresolved disagreement, repeated interpersonal conflict or a process concern. HR reviews the case and may involve the manager.",
                    "High: alleged harassment, discrimination, threats, violence, retaliation, serious safety risk or any complaint involving a senior leader. The case is escalated only after HR approves the escalation.",
                ),
            ),
            PolicySection(
                heading="5. Timelines",
                paragraphs=(
                    "HR acknowledges a formal grievance within 3 working days. The "
                    "assigned reviewer completes the initial investigation within 15 "
                    "working days. If more time is needed, the employee is informed in "
                    "writing with a revised date.",
                    "The employee may appeal an outcome within 10 working days. The "
                    "appeal is reviewed by a person who was not involved in the "
                    "original decision.",
                ),
            ),
            PolicySection(
                heading="6. Investigation and outcome",
                paragraphs=(
                    "The reviewer interviews the employee, the person named in the "
                    "grievance and relevant witnesses. Both sides are heard. The "
                    "reviewer documents findings, evidence and the recommended action.",
                    "Possible outcomes include no action, mediation, a process change, "
                    "coaching, a written warning, temporary reassignment or referral to "
                    "the disciplinary process. The employee receives a written summary "
                    "of the outcome, subject to confidentiality obligations.",
                ),
            ),
            PolicySection(
                heading="7. Escalation and non-retaliation",
                paragraphs=(
                    "A high-severity grievance is not escalated automatically. The "
                    "employee relations agent prepares a recommendation and the "
                    "escalation waits for a human HR approval. After approval, HR "
                    "Operations owns the case and records the handoff.",
                    "Any retaliation against a person who raises a grievance or "
                    "participates in an investigation is a separate disciplinary "
                    "matter. Retaliation should be reported immediately.",
                ),
            ),
            PolicySection(
                heading="8. Records and confidentiality",
                paragraphs=(
                    "Grievance records are stored in the HR workflow system with "
                    "restricted access. Records are retained for the period required "
                    "by law and company policy. Statistical summaries may be reported "
                    "without identifying individuals.",
                ),
            ),
        ),
    ),
    PolicyDocument(
        file_name="remote-work-policy.pdf",
        title="Remote Work Policy",
        version="1.6",
        owner="Human Resources and IT",
        effective_date="1 January 2026",
        sections=(
            PolicySection(
                heading="1. Purpose and eligibility",
                paragraphs=(
                    "This policy allows eligible employees to work remotely for part "
                    "of the week while maintaining collaboration, security and "
                    "performance. It applies to permanent employees who have completed "
                    "their probation and whose role can be performed off-site.",
                    "Employees on a performance improvement plan, in a role requiring "
                    "physical presence, or handling restricted data may be excluded "
                    "from remote work.",
                ),
            ),
            PolicySection(
                heading="2. Request and approval",
                paragraphs=(
                    "Employees may request up to 2 remote days per week. The reporting "
                    "manager approves the schedule and HR records it. A request for "
                    "more than 2 days per week needs director approval and must be "
                    "reviewed every quarter.",
                    "The request must be submitted at least 3 working days in advance "
                    "through the HR workflow system. Urgent remote work due to illness, "
                    "transport disruption or a family emergency may be approved by the "
                    "manager on the same day.",
                ),
            ),
            PolicySection(
                heading="3. Working hours and availability",
                paragraphs=(
                    "Remote employees follow the same core hours, 9:30 AM to 6:30 PM, "
                    "and must be reachable during meetings and agreed collaboration "
                    "windows. Response time on chat and email should match the office "
                    "expectation.",
                    "Employees must record attendance in the HR system, including the "
                    "remote status. Overtime requires prior manager approval.",
                ),
            ),
            PolicySection(
                heading="4. Equipment and reimbursement",
                paragraphs=(
                    "The company provides a laptop and approved collaboration tools. "
                    "Employees must use a reliable internet connection and a quiet, "
                    "professional workspace for calls.",
                    "A monthly internet allowance of INR 1,000 is available for "
                    "employees with an approved recurring remote schedule. Furniture "
                    "and home-office upgrades are not reimbursed without prior written "
                    "approval.",
                ),
            ),
            PolicySection(
                heading="5. Data security",
                bullets=(
                    "Use the company VPN when accessing internal systems.",
                    "Lock the screen when stepping away and keep the laptop password protected.",
                    "Do not use public computers or shared printers for confidential work.",
                    "Do not store employee or customer data on personal devices.",
                    "Report a lost device or suspected breach to IT and HR within 24 hours.",
                ),
            ),
            PolicySection(
                heading="6. Performance and collaboration",
                paragraphs=(
                    "Remote work is not a substitute for performance. Managers assess "
                    "output, availability and collaboration using the same standards as "
                    "office work. Employees must attend required meetings on camera when "
                    "asked and give advance notice of unavoidable conflicts.",
                    "Repeated missed deadlines, unavailability or security violations "
                    "may lead to revocation of the remote schedule.",
                ),
            ),
            PolicySection(
                heading="7. Health, safety and insurance",
                paragraphs=(
                    "Employees are responsible for a safe workspace at home. Work-related "
                    "injuries must be reported to HR within 24 hours. The company does "
                    "not provide home-office insurance unless required by law.",
                ),
            ),
            PolicySection(
                heading="8. Revocation and review",
                paragraphs=(
                    "HR or the manager may revoke a remote schedule with 7 days of "
                    "notice for business, performance or security reasons. Immediate "
                    "revocation is allowed for a serious security or conduct breach.",
                    "This policy is reviewed annually. Questions about eligibility "
                    "should be raised with the HR helpdesk.",
                ),
            ),
        ),
    ),
    PolicyDocument(
        file_name="posh-policy.pdf",
        title="Prevention of Sexual Harassment (POSH) Policy",
        version="2.0",
        owner="Internal Committee and Human Resources",
        effective_date="1 January 2026",
        sections=(
            PolicySection(
                heading="1. Purpose and legal framework",
                paragraphs=(
                    "This policy implements the Sexual Harassment of Women at Workplace "
                    "(Prevention, Prohibition and Redressal) Act, 2013 and its rules. "
                    "The company has zero tolerance for sexual harassment in any form.",
                    "The policy applies to all employees, contractors, interns, "
                    "candidates and visitors at company premises or company-sponsored "
                    "events, including virtual meetings and messaging channels.",
                ),
            ),
            PolicySection(
                heading="2. Definition of sexual harassment",
                paragraphs=(
                    "Sexual harassment includes any unwelcome act or behaviour with "
                    "sexual connotations, whether direct or implied. It may be physical, "
                    "verbal, non-verbal or written, and it may happen in person or "
                    "online.",
                ),
                bullets=(
                    "Unwelcome physical contact or advances.",
                    "Demand or request for sexual favours.",
                    "Sexually coloured remarks, jokes or comments about appearance.",
                    "Showing pornography or sexually explicit material.",
                    "Stalking, following or persistent unwanted contact.",
                    "Quid pro quo threats or promises linked to a work benefit.",
                ),
            ),
            PolicySection(
                heading="3. Reporting a complaint",
                paragraphs=(
                    "A complaint may be submitted to any member of the Internal "
                    "Committee (IC) in writing within 3 months of the incident. The IC "
                    "may extend the deadline for good reason, such as fear, trauma or "
                    "continuing conduct.",
                    "The complaint should include dates, times, locations, the people "
                    "involved and any supporting evidence. An employee may ask a "
                    "colleague or HR representative for help in writing the complaint.",
                ),
            ),
            PolicySection(
                heading="4. Internal Committee and process",
                paragraphs=(
                    "The IC includes a presiding officer, at least two employee members "
                    "and an external member with experience in sexual harassment "
                    "matters. The IC is responsible for receiving complaints, "
                    "investigating and recommending action.",
                    "The IC acknowledges the complaint within 7 working days and "
                    "completes the inquiry within 90 days. The parties are heard, "
                    "evidence is reviewed and a written report is issued.",
                ),
            ),
            PolicySection(
                heading="5. Interim relief",
                paragraphs=(
                    "During the inquiry, the IC may recommend interim measures such as "
                    "transferring the complainant or respondent, granting leave, "
                    "restricting contact or providing counselling. Interim measures "
                    "must not penalise the complainant.",
                ),
            ),
            PolicySection(
                heading="6. Confidentiality",
                paragraphs=(
                    "The identity of the complainant, respondent, witnesses and the "
                    "contents of the complaint are confidential. Information is shared "
                    "only with people who need it for the inquiry or for implementing "
                    "the outcome. A breach of confidentiality may lead to disciplinary "
                    "action.",
                ),
            ),
            PolicySection(
                heading="7. Non-retaliation and support",
                paragraphs=(
                    "Retaliation against a complainant, witness or IC member is "
                    "prohibited and is treated as a separate violation. Employees may "
                    "request counselling, medical support or a temporary change of "
                    "reporting line during the process.",
                    "A person who makes a complaint in good faith is protected even if "
                    "the complaint is not ultimately upheld.",
                ),
            ),
            PolicySection(
                heading="8. Outcomes and penalties",
                paragraphs=(
                    "If the complaint is upheld, the IC may recommend a written apology, "
                    "warning, withholding of promotion or increment, suspension, "
                    "termination or any other action allowed by law. The company "
                    "implements the recommendation and reports statistics as required.",
                    "Knowingly false complaints made with malicious intent may lead to "
                    "action, but an unproven complaint is not by itself evidence of "
                    "malicious intent.",
                ),
            ),
        ),
    ),
)
