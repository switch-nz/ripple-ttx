<?php
/**
 * The news from the exercises' region before anything goes wrong: [hours ago, section, headline, byline, summary, [paragraphs]].
 * Everything here is invented, and nothing gives away what happens in an exercise.
 */

declare(strict_types=1);

function things_local_news(): array
{
    return [
        [2, 'National', 'Harbour Street gets new water valves after 50 years', 'Tom Whitaker',
         'AquaFlow Water Services is replacing six valves that date from 1971. Most homes will keep their water on.',
         [
            'Orange cones are back on Harbour Street in Portwick, but this time there is good news under the road.',
            'AquaFlow Water Services is replacing six valves that have been there since 1971. When a pipe bursts today, the whole street loses its water. Once the new valves are in, only one block will.',
            'Café owner Gus Ferreira says trade has held up. "People walk around the cones and then feel they have earned a scone," he said.',
            'The company expects to finish by the end of the week. It will knock on doors before turning anyone\'s water off.',
         ]],
        [8, 'Politics', 'Should Harbour Street close to cars at weekends?', 'Ella Ngata',
         'Portwick District Council is asking residents about the block between the market and the wharf.',
         [
            'Portwick residents have until the end of the month to tell the council whether part of Harbour Street should be closed to cars at weekends.',
            'The plan covers the block between the market and the wharf. Stallholders say it would give families room to walk. Some shop owners worry about deliveries and parking.',
            'Forms are at the Town Hall, the library and the market stall, and people can also reply online. Councillors will vote next month.',
         ]],
        [14, 'Business', 'Port Maris has its busiest month ever', 'Jordan Price',
         'Apples, timber and wool pushed the port to 28,400 containers, and there is more to come.',
         [
            'More containers crossed the wharf at Port Maris last month than in any month before. The port counted 28,400, and more than half were filled with apples, timber or wool.',
            'Night work on Berth 2 will go on for two weeks while crane rails are replaced. The port has asked neighbours on Customs Lane to ring harbour control if the noise keeps them awake.',
            'Growers have welcomed the figures, but say the region depends on one road to the wharf and that it needs work before next season.',
         ]],
        [21, 'Technology', 'Fake parcel texts are back. Here is how to spot one', 'Priya Nair',
         'The messages ask for a small fee and link to a copy of a delivery company\'s website.',
         [
            'If you get a text about a parcel you never ordered, don\'t tap the link. Thousands of people in the region have had one this week.',
            'The message asks for a small "redelivery fee". The website it opens looks real, but it collects your card details.',
            'Delivery companies say they never ask for money by text. If you have paid, ring your bank straight away, using the number on the back of your card.',
            'You can also help other people: report the message, then delete it.',
         ]],
        [27, 'National', 'Winter ready: 412 new power poles for the region', 'Ashleigh Moana',
         'NorthGrid Energy finished the work three weeks early. Fernley valley lost its power five times last winter.',
         [
            'NorthGrid Energy has replaced 412 power poles across the region, three weeks ahead of its plan.',
            'Most of the work was in the Fernley valley, where homes lost power five times last winter. The longest cut lasted 31 hours.',
            'People in Fernley are pleased, but careful. "We are keeping the candles," said a volunteer at the community hall.',
         ]],
        [33, 'Life & Style', 'The repair bench that has mended 10,000 things', 'Harriet Lowe',
         'A lamp from 1996 took Tidewell Homewares past the mark. All it needed was a new switch.',
         [
            'Toasters, music boxes, a rocking horse with one ear: the repair benches in Tidewell Homewares\' stores have seen most things.',
            'Number 10,000 was a lamp, brought in by the granddaughter of the person who bought it in 1996. It needed a new switch, and it works perfectly.',
            'The company does not charge for small repairs. Staff say the hardest part of the job is telling people that something can\'t be saved.',
         ]],
        [40, 'Technology', 'Online criminals are choosing smaller targets, say researchers', 'Leon Carter',
         'Councils, clinics and local companies are now attacked as often as big business.',
         [
            'Criminals who break into computer systems and demand money are spending more time on smaller organisations, according to a yearly study.',
            'The researchers say that smaller organisations often have fewer people watching for trouble, and are under pressure to get their services back quickly.',
            'Their advice is plain. Keep a copy of important files somewhere that is not connected to the network, use a second step to sign in, and practise what you would do on a bad day.',
            '"The ones who recover well are the ones who had talked about it first," one researcher said.',
         ]],
        [46, 'National', 'Children get a quieter place to wait at Merrowbank', 'Ashleigh Moana',
         'The hospital\'s emergency department has a new room with soft lights and a mural by local students.',
         [
            'Children who need the emergency department at Merrowbank Hospital no longer have to wait with everyone else.',
            'A new room has soft lights, low chairs and a mural painted by students from Eastmoor School. It shows the harbour, with more octopuses than are usually found there.',
            'Nurses say children are calmer, and that it makes their checks quicker.',
         ]],
        [52, 'Sport', 'Eastmoor under-12s win the Valley Cup on penalties', 'Sam Taylor',
         'It took nine penalties each. The goalkeeper had never saved one before.',
         [
            'Eastmoor Ferns are the Valley Cup champions after a final that nobody at Riverside Park will forget.',
            'It was one goal each after extra time. After eight penalties each it was still level. Then goalkeeper Ana Whitfield, who is 11, dived the right way.',
            '"I just picked a side," she said.',
         ]],
        [60, 'Business', 'Direct flights to Port Alban take off', 'Nadia Osei',
         'SouthBank Air is flying twice a day from SkyHarbour. The trip takes just over three hours.',
         [
            'Travellers from SkyHarbour International Airport can now fly straight to Port Alban, without a change of plane.',
            'SouthBank Air will fly the route twice a day. The trip takes 3 hours and 10 minutes.',
            'The airport has also put new scanners in all its security lanes, so laptops can stay in bags. It says morning queues are about four minutes shorter.',
         ]],
        [70, 'Entertainment', 'Town Hall organ plays again after nine years of silence', 'Kade Wilson',
         'Volunteers cleaned all 2,310 pipes by hand. They found a sandwich in one of them.',
         [
            'The organ in Portwick Town Hall will be played on Saturday for the first time in nine years.',
            'Volunteers took it apart, cleaned 2,310 pipes and put it back together. They found coins, a glove and what was once a sandwich.',
            'The concert is free. The organist has asked people to bring a cushion.',
         ]],
        [82, 'National', 'Every penguin box on the breakwater is taken', 'Tom Whitaker',
         'All 24 nesting boxes at Port Maris have tenants. Dog owners are being asked to help.',
         [
            'It is a full house on the Port Maris breakwater, where little penguins have moved into all 24 nesting boxes.',
            'The boxes were built by volunteers from old wharf timber. The port has asked people to keep dogs on a lead and to leave their torches off after dark.',
         ]],
    ];
}
