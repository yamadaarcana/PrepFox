"""Original English exercises. One complete practice set per non-writing format."""
import grade1 as g


def item(stem, correct, options, explanation):
    return dict(stem=stem, correct=correct, options=options, explanation=explanation)


SAMPLES = {
    g.SENTENCE: dict(
        question="The independent audit did little to [1] investors’ fears. Its authors had examined only the company’s most profitable division.",
        pronunciation="/əˈleɪ/",
        items=[item("Gap 1", 3, ["vindicate", "exacerbate", "allay", "elicit"],
                    "To allay fears is to ease them. The narrow scope of the audit explains why it failed to reassure investors.")]),
    g.GAPS: dict(
        question="""When libraries digitize old newspapers, the number of articles available to researchers increases dramatically. The range of perspectives they encounter, however, can actually [1]. Newspapers printed by prosperous publishers are more likely to have survived in complete runs. Their pages are also more likely to be legible to software that converts photographs of print into searchable text.

This distinction matters because a search engine can give the impression that it has consulted every surviving page. A historian looking for reports of a strike might find hundreds of articles in national dailies and none in a local labor newspaper. The apparent silence of the labor press may be [2] a failure of the software to recognize the faded type in which the newspaper was printed.

Some archives now let readers see which pages the software was least confident about. This feature does nothing to repair a damaged page. [3], it can change how a historian interprets an empty list of results. A researcher who sees that the relevant issues were difficult to process has a reason to go back to the photographs and inspect them by hand.""",
        items=[
            item("Gap 1", 2, ["stabilize", "narrow", "diversify", "converge on a consensus"],
                 "A larger collection can still favor prosperous publishers, limiting the variety of views researchers find."),
            item("Gap 2", 4, ["a safeguard against", "a prerequisite for", "at odds with", "attributable to"],
                 "The software error is offered as a possible cause of the apparent silence."),
            item("Gap 3", 1, ["Nevertheless", "By the same token", "For instance", "Consequently"],
                 "The archive cannot repair a page, yet the warning is useful. The two claims require a contrast.")]),
    g.PASSAGE: dict(
        question="""The cost of a quiet harbor

To a passenger standing on the deck of a ferry, the loudest sound on a calm crossing may be the wind. Below the surface, however, a different soundscape prevails. As a propeller turns, changes in pressure can create tiny bubbles that collapse almost as soon as they form. The resulting noise can travel a considerable distance underwater, interfering with the calls that some marine mammals use to find one another.

It seemed reasonable, then, for a coastal authority to ask ferries to slow down near a seasonal feeding ground. Slower propellers generally produce fewer bubbles. Before adopting a permanent speed limit, the authority attached underwater microphones to a series of buoys along the route. The recordings confirmed that a passing ferry was quieter at lower speeds. But the researchers had also measured the intervals during which background noise was low enough for a particular call to be heard. These intervals had scarcely changed.

The explanation lay in the timetable. A slower vessel took longer to cross the feeding ground, so the sound it made, though less intense, persisted. Moreover, the ferries continued to depart at regular intervals. By the time one vessel was barely audible, the next was already approaching. The team wondered whether the same number of crossings could be arranged to leave longer periods of relative silence.

Operators agreed to a second trial. Ferries would arrive in small groups, with each vessel keeping a safe distance from the one ahead. The port would then remain quiet for a longer stretch. Some passengers objected that the new timetable made it harder to catch connecting trains. Railway officials agreed to adjust a handful of departures, and the trial went ahead.

The researchers recorded longer quiet intervals during the trial. They cautioned, however, that the microphones could establish only whether a call was likely to be audible. Whether animals actually used these opportunities to communicate, and whether doing so helped them to feed, would require observation of the animals themselves.""",
        items=[
            item("What prompted the authority to consider a speed limit?", 3,
                 ["Passengers complained about noise on deck.", "Ferries were disturbing the buoys.",
                  "Propeller noise could mask communication between animals.", "Operators wanted to reduce the number of crossings."],
                 "Collapsing bubbles generate noise that interferes with calls made by marine mammals."),
            item("Why did the first trial disappoint the researchers?", 1,
                 ["Quieter ferries remained within hearing range longer.", "The ferries made additional crossings.",
                  "The microphones could not distinguish individual vessels.", "Train schedules prevented the speed reduction."],
                 "Reducing peak volume also lengthened each passage. The regular departures left little silence between vessels."),
            item("What remains uncertain after the second trial?", 4,
                 ["Whether railway officials supported the trial.", "Whether ferries traveled in groups.",
                  "Whether the intervals of relative silence increased.", "Whether the animals benefited from the longer quiet periods."],
                 "The microphones measured an opportunity for communication. Actual behavior and feeding success still need investigation.")]),
    g.EXTENDED: dict(
        question="""When a forest moves

On the edge of a mountain village, workers have planted neat rows of seedlings. A colored tag on each trunk identifies the valley where its seeds were collected. Visitors often assume that the trees with the same color of tag will eventually be moved to a forest in that valley. In fact, the trees are intended to stay where they are. Their purpose is to help foresters decide whether the longstanding practice of planting trees close to the place where their seeds originated should be reconsidered.

There is a sound ecological argument for favoring local seeds. Over many generations, populations of the same species can acquire different responses to seasonal changes. A tree that opens its buds at the first hint of warmth may thrive in a mild valley. Higher up the mountain, the same response could expose its leaves to a late frost. Collecting seeds from the immediate vicinity of a proposed planting site has traditionally allowed foresters to take advantage of these differences without having to identify the factors responsible for them.

That convenient rule rests on an assumption about time. The conditions under which today's mature trees became established must resemble those their offspring will encounter. In much of the region, summers have become progressively drier. A seedling planted this year may have to endure several decades of increasingly severe drought before it can produce seeds of its own. By then, the climate on the mountain may resemble the one found much farther down the valley today.

The experimental plantation was established to test a tempting inference. If trees in the lower valley are accustomed to drought, perhaps their descendants would be better suited to the mountain of the future. During the first few summers the seedlings from the valley appeared to bear out this prediction. Even on plots that received no additional water, they put on more height than their mountain counterparts. A single unusually cold spring then reversed the ranking. Several of the tallest trees lost their new growth, whereas most of the local seedlings had yet to open their buds.

For one group of foresters, this reversal settled the question. They proposed retaining the traditional rule until the imported seedlings could be shown to survive every hazard typical of the mountain. Others pointed out an asymmetry in this proposal. The imported trees were being asked to withstand the extremes of the present climate, while the local trees were being given the benefit of the doubt about their ability to cope with the extremes of a future one.

The village has since adopted a more limited experiment. On each site, most of the seedlings still come from nearby trees. The remainder come from several valleys at different elevations. The trees are planted in small, clearly marked groups so that their performance can be compared. The village also reserves enough seed to repeat part of the planting after particularly difficult years.

This approach entails costs that a simple instruction to buy local seed would avoid. Someone must maintain the records, and the people who measure the trees decades from now must know precisely what the original planters did. The most consequential investment may therefore be the modest sum the village has set aside to maintain a permanent archive. Without it, a future generation could inherit a flourishing forest and still be unable to say which decisions had made it possible.""",
        items=[
            item("What has made local seed a convenient choice for foresters?", 2,
                 ["It guarantees faster growth in the first year.", "It exploits adaptation without demanding a detailed study of each trait.",
                  "It consistently produces trees that open their buds early.", "It makes the climate at different elevations more uniform."],
                 "The second paragraph describes the advantage of local adaptation even when its causes are unknown."),
            item("What did the cold spring demonstrate?", 4,
                 ["Imported trees are always less resilient to drought.", "Watering the local trees had concealed their weaknesses.",
                  "Summer growth is determined mainly by altitude.", "An advantage in one season can be offset by vulnerability in another."],
                 "The valley seedlings grew quickly in dry summers but suffered when an early start exposed them to frost."),
            item("Why did some foresters object to the proposed standard of proof?", 1,
                 ["It treated present risks to imported trees more strictly than future risks to local ones.",
                  "It overestimated the time needed for imported trees to produce seeds.",
                  "It ignored the possibility of another cold spring.", "It would require abandoning local seed immediately."],
                 "Only imported trees had to demonstrate their ability to survive the relevant extremes."),
            item("What would the archive enable future foresters to do?", 3,
                 ["Predict the timing of severe weather.", "Recover seeds from unsuccessful plantations.",
                  "Relate later outcomes to the original planting choices.", "Dispense with comparisons between plots."],
                 "Records preserve the origin and arrangement of seedlings so that later outcomes can be interpreted.")]),
    g.DIALOGUE: dict(
        question="A change to the exhibition",
        transcript="""A: We can still put the borrowed sketches in the front gallery if we fit blinds this week.
B: The lender has agreed to that, but the carpenter says the frames will have to come off the windows first.
A: Would that interfere with the school visits?
B: We'd have to close the entrance for two days. The education team has already arranged transport for six classes.
A: Then let's leave the photographs where they are and give the sketches the room behind the courtyard.
B: That would work. There's no direct sunlight in there anyway.""",
        items=[item("Why do the speakers decide to move the sketches?", 2,
                    ["To meet a request for more space.", "To avoid disrupting booked visits.",
                     "To make room for new photographs.", "To reduce the cost of borrowing them."],
                    "Fitting blinds would close the entrance during arranged school visits. The other room needs no blinds.")]),
    g.MONOLOGUE: dict(
        question="The orchard survey",
        transcript="""When our museum asked residents to report old fruit trees, we expected a map of the varieties once grown in this district. Instead, we got a remarkably detailed map of the bus network. Nearly every report came from a garden within a short walk of a bus stop. That was hardly surprising once we recalled how we had recruited our volunteers. Our posters had appeared almost exclusively inside buses.

For the second survey, we sent a postcard to a random selection of homes across the district. We also asked people without fruit trees to reply. Those responses gave us an idea of how much of each neighborhood we had actually surveyed. The original reports are still extremely valuable. Several have led us to varieties we thought had disappeared. But we use the newer survey when we want to estimate how common those varieties are.""",
        items=[
            item("What explained the pattern in the first set of reports?", 3,
                 ["Fruit trees survived best near roads.", "The museum offered free transportation.",
                  "The recruitment method favored people who traveled by bus.", "Gardeners had planted identical varieties along bus routes."],
                 "Most recruitment posters appeared on buses, so volunteers were drawn disproportionately from bus users."),
            item("Why were households with no trees invited to reply?", 1,
                 ["To establish the extent of coverage.", "To find new sites for orchards.",
                  "To identify trees that had died.", "To recruit volunteers to deliver postcards."],
                 "Negative reports helped distinguish surveyed areas without trees from places the survey had missed.")]),
    g.REAL_LIFE: dict(
        question="You need to collect a repaired laptop today. It is 5:10 p.m. You have your digital receipt but left your photo ID at home. You can reach the store in ten minutes.",
        transcript="""Our service desk closes at five thirty today. If you have a repair receipt on your phone, please go directly to the service desk. The printed collection slips issued by our sales staff are no longer necessary. After the desk closes, repaired items may be collected from the security office until seven. For security reasons, the officer on duty must see an original photo ID, even if you have a receipt. The lockers by the entrance are for new purchases only.""",
        items=[item("What should you do to get your laptop today?", 4,
                    ["Ask a sales assistant for a printed slip.", "Present the receipt at the security office.",
                     "Use the lockers after the service desk closes.", "Go straight to the service desk with your phone."],
                    "You can arrive at 5:20, before the desk closes. The phone receipt is sufficient there. Security requires photo ID.")]),
    g.INTERVIEW: dict(
        question="An interview with a theater director",
        transcript="""A: Your company tours small towns with a production that changes at every stop. Is that simply a matter of adapting to different stages?
B: That was the original intention. We perform in ordinary community halls, and the stage in one village can be half the size of the one in the next. But the changes that interest us now have very little to do with the dimensions of the building.
A: Can you give me an example?
B: In one scene, a young woman has to tell her parents that she intends to leave the family business. We used to play the scene as a confrontation. During a rehearsal in a fishing village, a local shopkeeper suggested that the mother might be relieved. She said that her own daughter had stayed in the village largely out of a sense of obligation, and that she wished the girl had felt free to leave.
A: Did you actually rewrite the scene?
B: We didn't change a word. The actress playing the mother put down the cup she was holding and took her daughter's hand. Suddenly the silence before her next line meant something entirely different. That's when we started inviting a handful of local residents to watch rehearsals everywhere we went.
A: Do those invitations ever produce conflicting suggestions?
B: Constantly. People sometimes assume we take a vote at the end of a rehearsal. In fact, a suggestion that everybody agrees with is rarely the most useful one. We pay particular attention when someone finds a character's behavior puzzling. It usually means we've made an assumption without realizing it.
A: There must be a point when the actors need to settle on a single interpretation.
B: For an individual performance, certainly. Actors have to trust one another on stage. We stop taking suggestions several hours before the audience arrives. But the next morning, as we load the van, we often start discussing a possibility that we rejected the night before. A choice that seemed wrong in one interpretation can be exactly what we need in another.""",
        items=[
            item("What did the shopkeeper's observation lead the company to do?", 1,
                 ["Convey a different reaction through a gesture.", "Give the mother an additional speech.",
                  "Set the play in a fishing village.", "Replace the confrontation with a new scene."],
                 "The actress took her daughter's hand. The director stresses that the text stayed the same."),
            item("Which kind of comment does the director particularly value?", 3,
                 ["One that resolves an argument by popular agreement.", "One that specifies a technical improvement.",
                  "One that exposes an unexamined assumption.", "One that can be adopted immediately."],
                 "When a resident cannot understand a character's behavior, the actors may discover an assumption they have overlooked.")]),
    g.CONVERSATION: dict(
        question="What is something you have recently learned outside work or school?",
        followup="What was the most difficult part of learning it, and how did you deal with that difficulty?"),
    g.SPEECH: dict(question="Public choices and individual responsibility", topics=[
        dict(topic="Should public museums be free to enter?", questions=[
            "Who should cover the cost of temporary exhibitions?",
            "How would your proposal affect small museums outside major cities?",
            "Would lower prices necessarily attract people who rarely visit museums?",
            "What evidence would make you reconsider your position?"]),
        dict(topic="Can shorter working weeks improve productivity?", questions=[
            "How would you measure the effect on productivity?",
            "Could hospitals adopt the same policy as offices?",
            "What happens if the workload stays the same?",
            "Should employers be allowed to set different rules for different teams?"]),
        dict(topic="Is it realistic to eliminate food waste in cities?", questions=[
            "Which part of the food supply chain should change first?",
            "How could households be persuaded to change their habits?",
            "Would strict penalties have unintended effects?",
            "Where should a city invest its first year of funding?"]),
        dict(topic="Should scientists have to explain their research to the public?", questions=[
            "How should researchers describe uncertain results?",
            "Who should pay for communication training?",
            "Are there cases where sharing information would be irresponsible?",
            "How would you assess whether public understanding improved?"]),
        dict(topic="Do international sporting events benefit their host cities?", questions=[
            "Which residents stand to gain the most?",
            "What could a city do with the venues afterward?",
            "Would the same argument apply to a small city?",
            "How long should a city wait before judging the outcome?"]),
    ]),
    g.FOLLOW_UP: dict(
        question="Should cities restrict private cars in their centers?",
        questions=["What is the strongest objection to your position?",
                   "How would your proposal affect people with limited mobility?",
                   "Would your answer change in a city with poor public transportation?",
                   "How could the city tell whether its policy was successful?"]),
}
