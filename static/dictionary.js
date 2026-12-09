/* Educational glossary. Read-only: no financial or account data is accessed. */
(()=>{'use strict';
const terms=[
['ABP','Annual Business Plan','Planning','The yearly plan for a business, including its targets, revenues, costs and investments.','A café plans sales and expenses for all 12 months of 2027.'],
['SBU','Strategic Business Unit','Planning','A distinct business or operating division with its own budget and performance targets.','A hotel and a café can have separate budgets within the same group.'],
['Fiscal year','Budget year','Planning','The 12-month period covered by a financial plan or report.','January to December 2027.'],
['Budget','Original budget','Planning','A financial plan estimating revenues and costs for a future period.','Plan ₱100,000 in sales and ₱70,000 in expenses.'],
['Actual','Actual results','Planning','Amounts that actually occurred, rather than planned amounts.','The budget was ₱100,000 in sales, but actual sales were ₱90,000.'],
['Budget variance','Variance analysis','Planning','The difference between actual results and budgeted amounts. Positive expense variance can mean overspending.','₱90,000 actual revenue − ₱100,000 budget = −₱10,000.'],
['Forecast','Financial forecast','Forecasting','An updated estimate of future performance using recent results or operational assumptions.','Revise next month’s sales estimate using recent customer volume.'],
['LBE / LE','Latest Best Estimate / Latest Estimate','Forecasting','A revised full-year estimate, combining actual results to date with a forecast for the remaining months.','₱300,000 actual revenue + ₱900,000 forecast = ₱1,200,000 full-year estimate.'],
['YTD','Year to date','Forecasting','Results accumulated from the beginning of the financial year through the selected period.','January–March sales of ₱100,000 each = ₱300,000 YTD.'],
['YoY','Year over year','Forecasting','Comparison with the corresponding period in the previous year.','(₱110,000 − ₱100,000) ÷ ₱100,000 × 100 = 10% growth.'],
['Moving average','Run rate','Forecasting','Average of recent periods used to estimate future performance.','(₱90,000 + ₱100,000 + ₱110,000) ÷ 3 = ₱100,000.'],
['Inflation','Price increase assumption','Forecasting','A general increase in prices that can raise the cost of supplies, labor or utilities.','₱10,000 in costs × 1.045 = ₱10,450 after a 4.5% increase.'],
['Revenue','Sales / income','Financial statements','Income earned from selling goods or services before deducting costs.','100 drinks × ₱120 = ₱12,000 in sales.'],
['COS / COGS','Cost of Sales / Cost of Goods Sold','Financial statements','Direct costs of goods or services sold, such as ingredients or laundry materials.','₱12,000 sales × 40% direct cost ratio = ₱4,800 COS.'],
['Gross profit','Gross earnings','Financial statements','Revenue remaining after deducting cost of sales.','₱12,000 revenue − ₱4,800 COS = ₱7,200 gross profit.'],
['Gross profit margin','Gross margin','Financial statements','Gross profit expressed as a percentage of revenue.','₱7,200 ÷ ₱12,000 × 100 = 60%.'],
['OpEx','Operating Expenses','Financial statements','Costs of running the business, such as utilities, supplies and marketing. This planner’s total OpEx also includes payroll and fixed charges.','₱15,000 payroll + ₱5,000 utilities + ₱10,000 rent = ₱30,000 total OpEx in this planner.'],
['EBITDA','Earnings Before Interest, Taxes, Depreciation and Amortization','Financial statements','A measure of operating earnings before financing costs, income taxes and depreciation or amortization. In this planner: gross profit less payroll, operating expenses and fixed charges. It is not cash flow.','₱100,000 revenue − ₱40,000 COS − ₱30,000 total OpEx = ₱30,000 EBITDA.'],
['EBITDA margin','EBITDA percentage','Financial statements','EBITDA as a percentage of revenue. A zero-revenue period has no meaningful margin.','₱30,000 ÷ ₱100,000 × 100 = 30%.'],
['EBIT','Earnings Before Interest and Taxes','Financial statements','Earnings after deducting depreciation and amortization from EBITDA.','₱30,000 EBITDA − ₱5,000 depreciation = ₱25,000 EBIT.'],
['EBT','Earnings Before Tax','Financial statements','Earnings after interest expense but before income tax.','₱25,000 EBIT − ₱2,000 interest = ₱23,000 EBT.'],
['EAT','Earnings After Tax','Financial statements','Earnings remaining after income tax is deducted.','₱23,000 EBT − ₱3,000 income tax = ₱20,000 EAT.'],
['P&L','Profit and Loss Statement / Income Statement','Financial statements','A report of revenue, expenses and profit or loss for a period.','Review sales, COS, operating expenses and earnings for June.'],
['Payroll','Manpower costs','Costs & investments','Employee wages and salaries, plus applicable benefits and contributions.','3 employees × ₱15,000 monthly wage = ₱45,000 before benefits.'],
['Fixed cost','Fixed charges','Costs & investments','A cost that does not normally change with output within a relevant range, such as contracted rent.','Monthly rent remains ₱20,000 even when sales decrease.'],
['Variable cost','Variable COS','Costs & investments','A cost that changes with production or sales volume.','100 cups × ₱35 ingredients per cup = ₱3,500.'],
['CapEx','Capital Expenditure','Costs & investments','Spending to acquire or improve long-lived assets rather than ordinary day-to-day expenses.','Purchase an espresso machine for ₱80,000; it is not automatically a full operating expense that month.'],
['Depreciation','Tangible asset expense','Costs & investments','Allocation of a tangible asset’s depreciable cost over its useful life.','₱60,000 asset ÷ 5 years = ₱12,000 annual straight-line depreciation, assuming no residual value.'],
['Amortization','Intangible asset expense','Costs & investments','Allocation of the cost of a finite-life intangible asset over its useful life.','₱24,000 software asset ÷ 3 years = ₱8,000 per year, assuming straight-line allocation.'],
['Interest','Financing expense','Costs & investments','The cost of borrowing money.','A ₱100,000 loan at 6% annual simple interest costs ₱6,000 for one year.'],
['KPI','Key Performance Indicator','Operational KPIs','A measurable indicator used to assess progress toward a business target.','Occupancy, average check and EBITDA margin are KPIs.'],
['ARN','Available Room Nights','Operational KPIs','The number of rooms available for sale multiplied by the days in the period.','50 rooms × 30 days = 1,500 available room nights.'],
['Occupancy','Occupancy rate','Operational KPIs','The percentage of available rooms or beds that are occupied.','900 occupied nights ÷ 1,500 available nights × 100 = 60%.'],
['ADR','Average Daily Rate','Operational KPIs','Average room revenue per occupied room night.','₱900,000 room revenue ÷ 900 occupied nights = ₱1,000 ADR.'],
['RevPAR','Revenue Per Available Room','Operational KPIs','Room revenue divided by available room nights; combines occupancy and room rate.','₱900,000 ÷ 1,500 available nights = ₱600 RevPAR.'],
['Cost per occupied room','CPOR','Operational KPIs','Cost allocated per occupied room night. This planner uses COS, payroll and OpEx excluding its fixed-charge category.','₱450,000 eligible costs ÷ 900 occupied nights = ₱500.'],
['Cover','Customer served','Operational KPIs','One guest served in a restaurant or café.','A party of four represents four covers.'],
['Average check','Average spending per cover','Operational KPIs','Average revenue earned per guest served.','₱12,000 revenue ÷ 100 covers = ₱120 per cover.'],
['Cover turns','Daily seat turnover','Operational KPIs','Average number of times each seat is used in one day.','50 seats × 2 turns = 100 covers per day.'],
['Revenue driver','Operational driver','Operational KPIs','A measurable input used to calculate projected sales.','Café revenue = seats × daily turns × days × average check.'],
['Processing volume','Production volume','Operational KPIs','Quantity of laundry processed or commissary products made.','1,500 kg × ₱60 per kg = ₱90,000 projected laundry revenue.'],
['GL','General Ledger','Controls & consolidation','The organized record of financial entries by account.','Record café sales under the food and beverage revenue account.'],
['COA','Chart of Accounts','Controls & consolidation','The list of account codes and names used to categorize transactions.','Account 4020 represents food and beverage revenue in this planner.'],
['USALI','Uniform System of Accounts for the Lodging Industry','Controls & consolidation','A hospitality accounting and reporting framework for organizing departmental revenues and expenses.','Separate rooms revenue from food and beverage revenue.'],
['QC','Quality Control','Controls & consolidation','Checks that required schedules and financial records are complete and valid before release.','Validate all required months and review the CapEx schedule.'],
['Audit trail','Change history','Controls & consolidation','A record of edits showing what changed and when.','A change from ₱10,000 to ₱12,000 in utilities is recorded.'],
['Consolidation','Group reporting','Controls & consolidation','Combining business-unit results into one financial report, removing internal transactions as appropriate.','Combine hotel, café and laundry reports into a group report.'],
['Intercompany elimination','Internal transfer adjustment','Controls & consolidation','Removal of matching internal revenue and expense to prevent double counting across business units.','Eliminate ₱10,000 internal laundry sales and matching hotel cost.'],
['FP&A','Financial Planning and Analysis','Controls & consolidation','The function responsible for budgeting, forecasting and analyzing financial performance.','Review profit targets and explain budget variances before release.'],
['GM','General Manager','Controls & consolidation','The manager responsible for the overall performance of a business unit.','In a real workflow the GM reviews and signs off on the business budget. Practice approvals are simulated here.'],
['A&G','Administrative and General','Costs & investments','Expenses for general administration rather than a specific revenue department.','Office supplies or administrative support costs.'],
['POM','Property Operations and Maintenance','Costs & investments','Expenses to operate and maintain buildings and equipment.','Repairing a hotel’s plumbing or maintaining café equipment.'],
['Break-even point','Break-even sales','Planning','Sales volume where total revenue equals total costs, assuming the chosen price and cost structure.','₱20,000 fixed costs ÷ (₱100 price − ₱60 variable cost) = 500 units.'],
['Cash flow','Cash inflows and outflows','Financial statements','Movement of actual cash into and out of a business. It can differ from reported profit.','₱50,000 collected − ₱40,000 paid = ₱10,000 net cash inflow.'],
['Net profit margin','Profit after tax margin','Financial statements','Earnings after tax divided by revenue, expressed as a percentage.','₱20,000 EAT ÷ ₱100,000 revenue × 100 = 20%.']
].sort((a,b)=>a[0].localeCompare(b[0]));
const categories=['All terms',...new Set(terms.map(t=>t[2]))].sort((a,b)=>a==='All terms'?-1:b==='All terms'?1:a.localeCompare(b));
let query='',category='All terms';
const normalize=s=>s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
function matches(){const tokens=normalize(query).split(/\s+/).filter(Boolean);return terms.filter(t=>(category==='All terms'||t[2]===category)&&tokens.every(k=>normalize(t.join(' ')).includes(k)));}
function cards(){const items=matches();return items.length?items.map(t=>`<article class="dictionary-card"><span class="dictionary-category">${esc(t[2])}</span><h3>${esc(t[0])}</h3><div class="dictionary-full">${esc(t[1])}</div><p>${esc(t[3])}</p><div class="dictionary-example"><strong>Example / formula</strong><div>${esc(t[4])}</div></div></article>`).join(''):'<div class="dictionary-empty">No matching terms. Try a shorter search or select All terms.</div>';}
function update(){const results=$('dictionary-results');if(!results)return;results.innerHTML=cards();$('dictionary-count').textContent=`${matches().length} of ${terms.length} terms`;}
window.budgetDictionaryView=()=>b('Budget Dictionary','Your quick guide to the financial terms used in RMGT Budget Planner.')+`<section class="dictionary-guide"><img src="/static/pixel-budgie.png" alt="" width="64" height="64"><div><strong>Budgie’s budgeting guide</strong><p>Look up an acronym, explore a topic, or learn from a simple peso-based example. These examples are for learning only and do not change your budget.</p></div></section><section class="panel dictionary-panel"><div class="dictionary-tools"><label for="dictionary-search">Search terms<input type="search" id="dictionary-search" placeholder="Try EBITDA, RevPAR or profit…" value="${esc(query)}" autocomplete="off"></label><label for="dictionary-filter">Topic<select id="dictionary-filter">${categories.map(c=>`<option${c===category?' selected':''}>${esc(c)}</option>`).join('')}</select></label><button type="button" class="btn" id="dictionary-reset">Clear filters</button></div><p id="dictionary-count" aria-live="polite">${matches().length} of ${terms.length} terms</p><div id="dictionary-results" class="dictionary-grid">${cards()}</div></section>`;
document.addEventListener('input',e=>{if(e.target.id==='dictionary-search'){query=e.target.value;update();}});
document.addEventListener('change',e=>{if(e.target.id==='dictionary-filter'){category=e.target.value;update();}});
document.addEventListener('click',e=>{if(e.target.closest('#dictionary-reset')){query='';category='All terms';$('dictionary-search').value='';$('dictionary-filter').value=category;update();$('dictionary-search').focus();}});
})();
