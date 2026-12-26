import json
def fv(pmt,r,n): return pmt*((1+r)**n-1)/r
def pay(P,r,n): return P*r/(1-(1+r)**-n)
LB=0.45359237; MI=1.609344
calc_expr=[
("what's 17 times 23","17*23"),
("846 divided by 6","846/6"),
("whats 15% of 240","0.15*240"),
("a jacket is $80 and 25% off, what do i pay","80*0.75"),
("bill is 64.50, tip 18%, total?","64.5*1.18"),
("we're splitting a $156 dinner between 4 people, how much each","156/4"),
("convert 5 miles to kilometres","5*MI"),
("how many km/h is 30 m/s","30*3.6"),
("convert 60 mph to metres per second","60*MI*1000/3600"),
("50 kg in pounds","50/LB"),
("72 fahrenheit in celsius please","(72-32)*5/9"),
("if i put 1000 in at 5% for 3 years how much is it after","1000*1.05**3"),
("invest $5,000 at 4% compounded monthly for 2 years, what's it worth at the end","5000*(1+0.04/12)**24"),
("i save 200 a month into an account paying 6% a year compounded monthly, how much do i have after 5 years","fv(200,0.06/12,60)"),
("monthly payment on a $20,000 car loan at 6% a year over 5 years?","pay(20000,0.06/12,60)"),
("average of 12, 15, 21 and 8","(12+15+21+8)/4"),
("drove 270 miles in 4.5 hours, what was my speed in mph","270/4.5"),
("ran 10 km in 50 minutes, speed in km/h?","10/(50/60)"),
("3 million times 4 thousand","3e6*4e3"),
("two hundred fifty plus one hundred twenty five","250+125"),
("what is 12.5 million divided by 5","12.5e6/5"),
("rent went from 1200 to 1350, what percent increase is that","(1350-1200)/1200*100"),
("price dropped from 80 to 60. percent decrease?","(80-60)/80*100"),
("what percent of 80 is 22","22/80*100"),
("a $120 coat is 30% off, then there's another 10% off the sale price, what's the final price","120*0.7*0.9"),
("salary 52,000, i get a 4% raise then another 3% the year after, what's my new salary","52000*1.04*1.03"),
("meal was 48 dollars, we add a 20% tip and split it 3 ways, how much does each person pay","48*1.2/3"),
("i drove 120 miles at 60 mph then 90 miles at 45 mph. how many hours total","120/60+90/45"),
("100 km at 50 km/h then 100 km at 100 km/h, what's the average speed for the whole trip in km/h","200/(100/50+100/100)"),
("3 shirts at $18.50 each and 2 hats at $12, with 8% sales tax, total?","(3*18.5+2*12)*1.08"),
("1500 at 3% a year for 2 years, then i add 500 and leave it another 2 years at the same rate, what is it then","(1500*1.03**2+500)*1.03**2"),
("i got 85, 90 and 78 on my tests, what do i need on the fourth to average 85","85*4-(85+90+78)"),
("a 5 km run at 6 min per km plus a 3 minute warm up, how many minutes in total","5*6+3"),
("convert 2.5 hours to seconds then divide that by 3","2.5*3600/3"),
("pizza is 14 dollars plus a 15% tip, split between 2, how much each","14*1.15/2"),
("increase 200 by 10% then decrease the result by 10%, what do you get","200*1.1*0.9"),
("45 litres of petrol at 1.85 per litre, minus a 5 dollar discount, what do i pay","45*1.85-5"),
("monthly payment on a 300000 mortgage at 4.5% for 30 years","pay(300000,0.045/12,360)"),
("100 km/h is how many miles per hour","100/MI"),
("how many litres per hour is 2 gallons per minute (US gallons)","2*3.785411784*60"),
("how many square feet is 12 square metres","12*10.7639104167"),
("i put aside 3000 at the end of each year at 7% a year for 10 years, what is the pot","fv(3000,0.07,10)"),
("a train covers 150 miles in 2 hours 30 minutes, what's that in mph","150/2.5"),
("twelve percent of three hundred and fifty","0.12*350"),
("phone bill is 85 plus 20% tax and i split it equally with my roommate, what's my half","85*1.2/2"),
("the average of 4 numbers is 20. add a fifth number, 30, and what's the new average","(80+30)/5"),
("1.5 million joules in kilojoules","1.5e6/1000"),
("2 to the power of 10 minus 24","2**10-24"),
("tip: 15% on 82 dollars, how much is the tip","0.15*82"),
("2.5 thousand times 4","2500*4"),
]
assert len(calc_expr)==50,len(calc_expr)
env=dict(fv=fv,pay=pay,LB=LB,MI=MI)
calc=[{"text":t,"answer":round(eval(e,{},env),4),"kind":k} for (t,e),k in zip(calc_expr,
 [0]*50)]
TWO={24,25,26,27,28,29,30,31,32,33,34,35,36,37,44,45,46,27+0}
for i,c in enumerate(calc):
    t=c["text"].lower()
    c["kind"]=("twostep" if i in TWO or i in range(24,38) else "loan" if "payment" in t else "savings" if ("save" in t or "put aside" in t) else "compound" if ("invest" in t or "put 1000" in t) else "unit" if i in (6,7,8,9,10,38,39,40,42,46) else "speed" if i in (16,17,42) else "average" if i==15 else "words" if i in (18,19,20,43,49) else "percent" if i in (2,3,4,21,22,23,48) else "arith")
nulls=["my 3 kids all need their second vaccine, when should i book","what's the interest rate on a mortgage usually","how much is 20% of my salary","convert my height to metres","i'm 25 and want to retire at 65, will 100k be enough","is 7 a prime number","write 3 bullet points about 5 ways to save money","what's the tip on my bill","can you work out my loan payment","how long to drive to the airport at 60 mph","remind me at 5pm to call mum","book a table for 4 at 7","who won the 2018 world cup","what does 401k mean","should i take the 10% raise or the extra 5 days off","what is compound interest","my flight is 2 hours long, how fast is that","i have 3 meetings today and 2 deadlines, help me prioritise","convert 50 to kg","what's 15% of","what's the average of my grades this term","how many calories are in 2 eggs","find me flights under $400 for 2 people","how fast is the speed of light","explain why 0.1 + 0.2 isn't 0.3 in floating point","my rent went up, what's the percent increase","if i invest 10000 how much will i have","split the bill 4 ways","summarize chapter 12 in 200 words","i take 2 ibuprofen every 6 hours, is that ok"]
assert len(nulls)==30
calc+= [{"text":t,"answer":None,"kind":"none"} for t in nulls]
T=[ # wants_done True
"could you draft an email to my landlord asking to fix the heating?","can you plan a 3 day trip to lisbon for me","please set up a weekly meal plan with 1800 calories a day","could you book me a dentist appointment next tuesday morning?","would you mind putting together a study schedule for my chem final","can you make a budget spreadsheet for my monthly expenses?","could you write a cover letter for a junior data analyst job?","can you remind me to renew my passport in march?","can you organize my downloads folder by file type?","can you write me a python script that renames all my photos by date?","help me file my expense report for the conference","could you negotiate a lower rate on my internet bill for me","create a packing list for a week of hiking","set up a savings plan so i can have 5k by next june","fix the failing unit test in my login module","schedule a call with my advisor for sometime this week","can you translate this contract clause into plain english and send me the summary?","would you be able to get me a refund for the broken blender? i have the receipt","draft a polite message declining the wedding invite","could you build me a landing page for my bakery?","write the thank you notes for my shower guests","can you plan my week so i can finish the thesis chapter by friday?","can you find and book the cheapest train to leeds on sat","prepare flashcards from my biology notes","please cancel my gym membership before it renews","could you set up automatic backups for my laptop","sort out my insurance claim form for the cracked phone","make me a workout routine for 3 days a week, no equipment","can you refactor this function so it doesnt use globals","help me prep for my interview on thursday","i want to lose 5kg by march, build me a plan","could you write a sql query that lists customers who didnt order in 90 days?","draft a prior authorization letter for my physio sessions","organise a surprise party for my sister on the 14th","can u set a reminder to take my meds at 8am","convert this csv of invoices into a tidy pivot table","write me a 10 minute talk on renewable energy for my class","get my tax documents together for the accountant","please add dark mode to the settings page of my app","arrange a carpool rota for the school run"]
F=[ # False
"what is the difference between a roth and traditional ira","why is the sky blue","how does a vaccine train the immune system?","i think python is better than javascript for beginners","whats the capital of australia","explain recursion like im five","is it normal to feel tired after a flu shot","do you think its worth getting a masters in stats","how do mortgages work in the uk","what causes inflation","what does a hash map do under the hood?","which is healthier, oats or granola","who was the first person to walk on the moon","curious how git rebase differs from merge","my opinion is that open plan offices are awful","how long does a covid test stay positive","what's a good way to think about risk vs return?","tell me about the french revolution","is it better to pay off debt or invest","what does the deductible on my health plan mean","why does my laptop fan get so loud","how do i know if a website is safe","what are the side effects of metformin","explain how compound interest works","are electric cars really better for the environment?","what is a p value","i was wondering what the best time to sleep is","the meeting got moved to 3pm apparently","why do cats purr","what's the meaning of the word ephemeral","how is docker different from a vm","just thinking that taxes are confusing this year","which programming language should i learn first","what happens if i miss a loan payment","what is an hsa and who qualifies","did the roman empire really fall in 476","how does a credit score get calculated","tbh i dont get why people like crypto","what is the best way to learn spanish quickly?","wat does api stand for"]
assert len(T)==40 and len(F)==40
intent=[{"text":t,"wants_done":True} for t in T]+[{"text":t,"wants_done":False} for t in F]
tq=sum(t.rstrip().endswith("?") or t.lower().startswith(("could you","can you","can u","would you")) for t in T)
fnq=sum(not t.rstrip().endswith("?") for t in F)
print(len(calc),sum(c["answer"] is not None for c in calc),sum(c["answer"] is None for c in calc),len(intent),tq,fnq)
json.dump({"calc":calc,"intent":intent},open("heldout-requests.json","w"),indent=1)
d=json.load(open("heldout-requests.json"));print(len(d["calc"]),len(d["intent"]))
print([ (c["text"][:30],c["answer"]) for c in calc[:50] if c["kind"] in("loan","savings","compound")])
from collections import Counter;print(Counter(c["kind"] for c in calc))
