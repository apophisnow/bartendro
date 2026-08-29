PRAGMA foreign_keys=OFF;
BEGIN TRANSACTION;
CREATE TABLE booze (
	id INTEGER NOT NULL, 
	name TEXT NOT NULL, 
	brand TEXT, 
	"desc" TEXT NOT NULL, 
	abv INTEGER, type INTEGER DEFAULT 0, 
	PRIMARY KEY (id)
);
INSERT INTO booze VALUES(1,'Vodka','Generic ','Vodka made from grains with no added flavors.',40,1);
INSERT INTO booze VALUES(2,'Sour Apple Pucker','DeKuyper','Apple flavored schnapps. ',15,3);
INSERT INTO booze VALUES(3,'Peppermint Schnapps','Generic','A peppermint-flavored spirit. ',27,0);
INSERT INTO booze VALUES(4,'Orange Juice','Generic','The juice made from the funny little orange balls that grow on trees.',0,3);
INSERT INTO booze VALUES(5,'Rum, Dark','','A stronger flavor than light or gold rum; with hints of spice and caramel or molasses overtones. ',40,1);
INSERT INTO booze VALUES(6,'Tequila','Generic ','Your favorite tequila. ',30,1);
INSERT INTO booze VALUES(7,'Whiskey','','Standard sour mash Tennessee whiskey. ',40,1);
INSERT INTO booze VALUES(8,'Cranberry Juice','Generic','Juice made from cranberries.',0,3);
INSERT INTO booze VALUES(9,'Grenadine','Rose''s','A deep red syrup used for both flavor and color. ',0,3);
INSERT INTO booze VALUES(10,'Margarita Mix','Generic ','For those of you who don''t have the time to squeeze limes and want a quick and dirty margarita. ',0,0);
INSERT INTO booze VALUES(11,'Baileys','Baileys','A liqueur made with Irish whiskey and cream.',17,0);
INSERT INTO booze VALUES(12,'Kahlua','Kahlua','A Mexican coffee-flavored rum-based liqueur.',20,0);
INSERT INTO booze VALUES(13,'Cinnamon Schnapps','Generic ','Spicy cinnamon flavored schnapps for everyone who loves Atomic Fireballs. ',40,0);
INSERT INTO booze VALUES(14,'Butterscotch Schnapps','Generic ','A liqueur that tastes like the candy of the same name. ',20,3);
INSERT INTO booze VALUES(15,'Olive Juice','Generic ','Juice strained from a jar olives. ',0,0);
INSERT INTO booze VALUES(16,'Vermouth, Dry','Martini & Rossi','A fortified white wine, infused, distilled or macerated with herbs, spices, caramel and other ingredients. ',18,0);
INSERT INTO booze VALUES(17,'Gin','Generic','A spirit derived from juniper berries. ',30,1);
INSERT INTO booze VALUES(18,'Port','Generic ','A sweet, red, fortified wine. ',20,1);
INSERT INTO booze VALUES(19,'Grapefruit Juice ','Homemade','Juice squeezed from grapefruits.',0,2);
INSERT INTO booze VALUES(20,'Red Wine','Generic ','Your favorite vintage of red wine. ',14,1);
INSERT INTO booze VALUES(21,'Rum, Light','','White, silver, or light rum they''re all synonymous. ',40,1);
INSERT INTO booze VALUES(22,'Sweet and Sour Mix','Generic ','A blend of lemon juice, lime juice and sugar. ',0,3);
INSERT INTO booze VALUES(23,'Cognac','Generic ','A variety of brandy, named after a town in France. ',40,1);
INSERT INTO booze VALUES(24,'Triple Sec','Generic ','An orange-flavoured liqueur made from the dried peels of bitter and sweet oranges. ',15,3);
INSERT INTO booze VALUES(25,'Amaretto','Generic ','An almond liqueur.',24,3);
INSERT INTO booze VALUES(26,'Lemon Juice','Homemade','Pressed juice made of lemons. ',0,2);
INSERT INTO booze VALUES(27,'Pineapple Juice','Generic ','Pineapple juice, preferably not from concentrate.',0,3);
INSERT INTO booze VALUES(28,'Lime Juice','Homemade','Pressed juice of limes. ',0,2);
INSERT INTO booze VALUES(29,'Peach Schnapps','Generic ','A strong dry spirit made with peaches. ',15,3);
INSERT INTO booze VALUES(30,'Jägermeister','Jägermeister','An herbal liqueur made in Germany.  ',35,1);
INSERT INTO booze VALUES(31,'Tequila, Silver','Kirkland Signature ','A nice agave flavor throughout and no real burn or linger at the end. Has a fairly thin body with no bitterness. ',40,1);
INSERT INTO booze VALUES(32,'Raspberry Juice','Mother nature','Pressed raspberries, nothing else. Could be tart or sweet, so be careful when you use this!',0,0);
INSERT INTO booze VALUES(33,'Creme de Cacao','Generic','A dark brown or clear chocolate-flavored liqueur made from the cacao seed.',25,0);
INSERT INTO booze VALUES(34,'Nungaberry Juice','Mothernature','Made from pressed nungaberries from Tanzania. Be careful to remove all the poisonous thorns before squeezing the berries! Somewhat like the Fugu of the berry world, the reward is worth the effort!',0,0);
INSERT INTO booze VALUES(35,'Agave Nectar','Generic ','A sweetener produced from several species of agave. Sweeter and thinner than honey.',0,3);
INSERT INTO booze VALUES(36,'Tequila, Jalapeño Infused ','Homemade','Tequila infused with jalapeño for those who like it spicy! ',40,1);
INSERT INTO booze VALUES(37,'Cilantro Water','Homemade ','Blended cilantro and water is combined and allowed to rest. The cilantro is then strained, leaving a refreshing liquid perfect for summer cocktails. ',0,0);
INSERT INTO booze VALUES(38,'Pomegranate Juice','Generic','Juice from pomegranates. ',0,2);
INSERT INTO booze VALUES(39,'Tequila, Coffee Infused ','Homemade','Tequila infused with coffee. Infusion can be done using one of Bartendro''s dispensers. ',40,1);
INSERT INTO booze VALUES(40,'Milk','Generic ','Milk from cows. ',0,0);
INSERT INTO booze VALUES(41,'Mango Juice','Mother nature',replace(replace('Pureed mangos, for a tropical flavor and full mouth feel.\r\n','\r',char(13)),'\n',char(10)),0,3);
INSERT INTO booze VALUES(42,'Apple Juice','Mother nature',replace(replace('Pressed apples, without pulp. Nice and crisp in lots of cocktails!\r\n','\r',char(13)),'\n',char(10)),0,3);
INSERT INTO booze VALUES(43,'Pear Juice','Mother Nature',replace(replace('The clean flavor of pears! Adds a subtle flavor to your sneaky new cocktail designs!\r\n\r\n\r\n','\r',char(13)),'\n',char(10)),0,3);
INSERT INTO booze VALUES(44,'Grand Marnier','Grand Marnier','An orange-flavored brandy based liqueur.',40,3);
INSERT INTO booze VALUES(45,'Tequila, Gran Centenario','Centenario','An award winning Mexican 100% blue agave tequila. Rested in oak barrels for a smooth, rich flavor. ',40,1);
INSERT INTO booze VALUES(46,'Simple Syrup','Homemade','A sugar based simple syrup with 2 parts water to 1 part sugar.',0,3);
INSERT INTO booze VALUES(47,'Midori','Generic ','A bright, green-coloured, melon-flavored cordial. ',20,3);
INSERT INTO booze VALUES(48,'Coconut Milk','Generic ','The liquid extracted from the meat of a coconut. ',0,3);
INSERT INTO booze VALUES(49,'Creme de Menthe ','Generic','A sweet, mint flavored liqueur.',11,0);
INSERT INTO booze VALUES(50,'Blue Raspberry Mix, Rose''s','Rose''s','A sweet blue raspberry mixer.',0,3);
INSERT INTO booze VALUES(51,'Cointreau','Cointreau','A brand of triple sec (orange-flavored liqueur) produced in France.',40,0);
INSERT INTO booze VALUES(52,'Chambord','Chambord','A liqueur made from red and black raspberries, Madagascar vanilla, Moroccan citrus peel, honey and cognac.',16,1);
INSERT INTO booze VALUES(53,'Brandy','Generic','A spirit produced by distilling wine, typically aged in wooden casks.',40,1);
INSERT INTO booze VALUES(54,'Galliano','Galliano','A sweet Italian herbal liqueur. Its ingredients include vanilla, star anise, Mediterranean anise, ginger, citrus, juniper, musk yarrow, and lavender.',30,0);
INSERT INTO booze VALUES(55,'Vodka, Blavad Black ','Blavad Black ','An 80-proof black vodka distilled in the United Kingdom. It is marketed on the liquor''s unique black color that derives from black catechu, i.e. extracts from the heartwood of Burmese catechu acacia trees.',40,1);
INSERT INTO booze VALUES(56,'Bitters, Angostura','Angostura','Concentrated bitters made of water, 44.7% alcohol, and herbs and spices. Made by House of Angostura in Trinidad and Tobago.',45,0);
INSERT INTO booze VALUES(57,'Pickle Juice','Generic','Juice strained from a jar of pickles.',0,0);
INSERT INTO booze VALUES(58,'Vodka, Bacon Infused','Homemade','Infuse vodka with bacon and strain. ',40,1);
INSERT INTO booze VALUES(59,'Ratafia','','Catalonia herb liqueur that is sweet mild and delicious.',26,0);
INSERT INTO booze VALUES(60,'Vermouth, Sweet','Generic','A sweet, red fortified wine flavored with botanicals.',16,3);
INSERT INTO booze VALUES(61,'Campari','Campari','An Italian bitter liqueur with a distinctive red color.',24,2);
INSERT INTO booze VALUES(62,'Maraschino Liqueur','Luxardo','A clear cherry liqueur made from Marasca cherries.',32,3);
INSERT INTO booze VALUES(63,'Crème de Violette','Generic','A violet-flavored liqueur with a distinctive floral character.',20,3);
INSERT INTO booze VALUES(64,'Vodka, Citrus','Generic','Citrus-flavored vodka.',40,1);
INSERT INTO booze VALUES(65,'Bourbon','Generic','American whiskey distilled from a grain mixture that is at least 51% corn.',40,1);
CREATE TABLE drink_name (
	id INTEGER NOT NULL, 
	name TEXT NOT NULL, 
	sortname TEXT NOT NULL, 
	is_common INTEGER, 
	PRIMARY KEY (id)
);
INSERT INTO drink_name VALUES(1,'Sour Apple Martini','',0);
INSERT INTO drink_name VALUES(2,'Black Unicorn','',0);
INSERT INTO drink_name VALUES(3,'Beach Bum','',0);
INSERT INTO drink_name VALUES(4,'SND Margarita','',0);
INSERT INTO drink_name VALUES(5,'Toasted Almond','',0);
INSERT INTO drink_name VALUES(6,'Screaming Orgasm','',0);
INSERT INTO drink_name VALUES(7,'Firecracker','',0);
INSERT INTO drink_name VALUES(8,'Oatmeal Cookie','',0);
INSERT INTO drink_name VALUES(9,'Schmutz ','',0);
INSERT INTO drink_name VALUES(10,'Iguana','',0);
INSERT INTO drink_name VALUES(11,'Cum scorcher','',0);
INSERT INTO drink_name VALUES(12,'Buttery Nipple','',0);
INSERT INTO drink_name VALUES(13,'Carrot Cake','',0);
INSERT INTO drink_name VALUES(14,'Girl Scout Cookie','',0);
INSERT INTO drink_name VALUES(15,'Pure Ecstasy','',0);
INSERT INTO drink_name VALUES(16,'Mudslide','',0);
INSERT INTO drink_name VALUES(17,'Port in a Storm','',0);
INSERT INTO drink_name VALUES(18,'Golden Apple','',0);
INSERT INTO drink_name VALUES(19,'Baby Guinness','',0);
INSERT INTO drink_name VALUES(20,'Big Red','',0);
INSERT INTO drink_name VALUES(21,'Black Russian','',0);
INSERT INTO drink_name VALUES(22,'Butterballs','',0);
INSERT INTO drink_name VALUES(23,'Adam & Eve','',0);
INSERT INTO drink_name VALUES(24,'Caramel Apple','',0);
INSERT INTO drink_name VALUES(25,'Werther''s Original','',0);
INSERT INTO drink_name VALUES(26,'Gummy Bears','',0);
INSERT INTO drink_name VALUES(27,'Hot Scott','',0);
INSERT INTO drink_name VALUES(28,'Open Source Raspberry Margarita','',0);
INSERT INTO drink_name VALUES(29,'Cape Cod ','',0);
INSERT INTO drink_name VALUES(30,'Dirty Martini','',0);
INSERT INTO drink_name VALUES(31,'F#@& Me Shoes','',0);
INSERT INTO drink_name VALUES(32,'Whiskey Sour','',0);
INSERT INTO drink_name VALUES(33,'Greyhound','',0);
INSERT INTO drink_name VALUES(34,'Cosmopolitan','',0);
INSERT INTO drink_name VALUES(35,'Apple Jolly Rancher','',0);
INSERT INTO drink_name VALUES(36,'Real Whiskey Sour','',0);
INSERT INTO drink_name VALUES(37,'Kamikaze','',0);
INSERT INTO drink_name VALUES(38,'Lemon Drop','',0);
INSERT INTO drink_name VALUES(39,'DoomFrog''s Delight','',0);
INSERT INTO drink_name VALUES(40,'Vodka Gimlet','',0);
INSERT INTO drink_name VALUES(41,'Gin Gimlet','',0);
INSERT INTO drink_name VALUES(42,'Fuzzy Navel','',0);
INSERT INTO drink_name VALUES(43,'Count Drac''s Cosmoplitan','',0);
INSERT INTO drink_name VALUES(44,'Tequila Sunrise','',0);
INSERT INTO drink_name VALUES(45,'Vodka Lemon','',0);
INSERT INTO drink_name VALUES(46,'Top Shelf Margarita','',0);
INSERT INTO drink_name VALUES(47,'Authentic Margarita','',0);
INSERT INTO drink_name VALUES(48,'Dirty Sanchez','',0);
INSERT INTO drink_name VALUES(49,'Pomegranate Margarita','',0);
INSERT INTO drink_name VALUES(50,'White Oxacan','',0);
INSERT INTO drink_name VALUES(51,'Red Rover','',0);
INSERT INTO drink_name VALUES(52,'Low Carb Vodka Lemon','',0);
INSERT INTO drink_name VALUES(53,'Snakebite','',0);
INSERT INTO drink_name VALUES(54,'Whiskey Lemonade','',0);
INSERT INTO drink_name VALUES(55,'Washington Apple','',0);
INSERT INTO drink_name VALUES(56,'Amaretto Sour','',0);
INSERT INTO drink_name VALUES(57,'B-28','',0);
INSERT INTO drink_name VALUES(58,'Baileys & Amaretto','',0);
INSERT INTO drink_name VALUES(59,'Broken Down Golf Cart','',0);
INSERT INTO drink_name VALUES(60,'Blenheim','',0);
INSERT INTO drink_name VALUES(61,'Port Cocktail ','',0);
INSERT INTO drink_name VALUES(62,'Emerald Martini','',0);
INSERT INTO drink_name VALUES(63,'2nd Period','',0);
INSERT INTO drink_name VALUES(64,'Butter Kahlua Bliss','',0);
INSERT INTO drink_name VALUES(65,'Brown Cow','',0);
INSERT INTO drink_name VALUES(66,'Buttermilk','',0);
INSERT INTO drink_name VALUES(67,'Pain Killer','',0);
INSERT INTO drink_name VALUES(68,'Piña Colada ','',0);
INSERT INTO drink_name VALUES(69,'Bahama Mama','',0);
INSERT INTO drink_name VALUES(70,'Saoco','',0);
INSERT INTO drink_name VALUES(71,'Rum Screwdriver','',0);
INSERT INTO drink_name VALUES(72,'Tequlia Screwdriver','',0);
INSERT INTO drink_name VALUES(73,'Calypso Baby ','',0);
INSERT INTO drink_name VALUES(74,'Florida Sunshine ','',0);
INSERT INTO drink_name VALUES(75,'Martini The Monster','',0);
INSERT INTO drink_name VALUES(76,'Hairy Navel','',0);
INSERT INTO drink_name VALUES(77,'Mr. Mistofoles','',0);
INSERT INTO drink_name VALUES(78,'Penelope’s Pitstop ','',0);
INSERT INTO drink_name VALUES(79,'White Russian','',0);
INSERT INTO drink_name VALUES(80,'BaconUp','',0);
INSERT INTO drink_name VALUES(81,'Screwdriver','',0);
INSERT INTO drink_name VALUES(82,'Baileys only!','',0);
INSERT INTO drink_name VALUES(83,'White Catalan','',0);
INSERT INTO drink_name VALUES(84,'Barcelona Mudslide','',0);
INSERT INTO drink_name VALUES(85,'Old Fashioned','',0);
INSERT INTO drink_name VALUES(86,'Manhattan','',0);
INSERT INTO drink_name VALUES(87,'Aviation','',0);
INSERT INTO drink_name VALUES(88,'Boulevardier','',0);
CREATE TABLE drink (
	id INTEGER NOT NULL,
	"desc" TEXT NOT NULL,
	name_id INTEGER NOT NULL, sugg_size integer not null default 118, style TEXT DEFAULT '', image_light TEXT DEFAULT '', image_dark TEXT DEFAULT '', popular integer default 0, available INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(name_id) REFERENCES drink_name (id)
);
INSERT INTO drink VALUES(1,'A fruity martini made with tart apple pucker and vodka. Stir or shake after it''s dispensed.',1,120,1,1);
INSERT INTO drink VALUES(2,'The Black Unicorn combines all of the creamy and rich boozes into a smooth and sweet cocktail.',2,120,0,1);
INSERT INTO drink VALUES(3,'Pineapple juice and dark rum for a fruity taste with a punch!',3,120,0,1);
INSERT INTO drink VALUES(4,'A strong margarita that has been honed to perfection by the cocktail whores of Sunday Night Dinner (you know who you are). It maintains a healthy proportion of tequila, and simple syrup instead of agave. ',4,120,0,1);
INSERT INTO drink VALUES(5,'Get toasty with this Kahlua and Amaretto drink. ',5,120,1,1);
INSERT INTO drink VALUES(6,'Having one too many of these will not result in a screaming orgasm, just sayin''.',6,120,0,1);
INSERT INTO drink VALUES(7,'The tequila in this drink amplifies the cinnamon schnapps for a firecracker in your...',7,120,0,1);
INSERT INTO drink VALUES(8,'A drinkable oatmeal cookie with no hidden raisins! ',8,120,0,1);
INSERT INTO drink VALUES(9,'A liquor forward concoction created by a Kickstarter backer. Shake with ice strain into chilled rocks glass.',9,120,0,1);
INSERT INTO drink VALUES(10,'This sounds like trouble. Get one and tell us about it.',10,120,0,1);
INSERT INTO drink VALUES(12,'Creamy mix gives a nice buttery Baileys flavor. Smooth as a baby''s butt!',12,120,1,1);
INSERT INTO drink VALUES(13,'Cinnamon Schnapps, Baileys, and Kahlua combine in a magical fashion to create  a drinkable version of your favorite cake. ',13,120,0,1);
INSERT INTO drink VALUES(14,'It''s a drink, get your mind out of the gutter!',14,120,0,1);
INSERT INTO drink VALUES(15,'Similar to a Mudslide, but not as strong. This sweeter version is made for you to sip on.',15,120,0,1);
INSERT INTO drink VALUES(16,'Rich but potent, creamy, coffee, chocolaty drink. Not quite as dirty as it sounds. Greg Junell''s favorite.',16,120,1,1);
INSERT INTO drink VALUES(17,'A wine cocktail that will keep your ship at bay during any storm. ',17,120,0,1);
INSERT INTO drink VALUES(18,'Crisp and tart with a cinnamon bite. ',18,120,0,1);
INSERT INTO drink VALUES(19,'Dark, chocolaty, and sweet. Good things do come in small packages.',19,120,0,1);
INSERT INTO drink VALUES(20,'Tastes just like the namesake gum.',20,120,0,1);
INSERT INTO drink VALUES(21,'If you drink too many of these, some big black Russian dude will come to get you.',21,120,0,1);
INSERT INTO drink VALUES(22,'Buttery drink with a taste of Kahlua. It''s best to drink these balls.',22,120,0,1);
INSERT INTO drink VALUES(23,replace(replace('The real reason they got kicked out of the garden. \r\n\r\nThis strong cocktail has a hint of cranberry to go with the apple.','\r',char(13)),'\n',char(10)),23,120,0,1);
INSERT INTO drink VALUES(24,'A caramel apple in a glass!',24,120,0,1);
INSERT INTO drink VALUES(25,'A sweet drink that tastes like its namesake candy. ',25,120,0,0);
INSERT INTO drink VALUES(26,'If you love tearing into those delicious bags of colorful bears, look no further. This drink is a little sweet, a little tart and really tasty.',26,120,1,1);
INSERT INTO drink VALUES(27,'Creamy cinnamon explosion in your mouth! ',27,120,0,1);
INSERT INTO drink VALUES(28,'A Kickstarter backer drink which adds the raspberry flavor of Chambord to a margarita. Add to a salt rimmed glass for extra zazz. ',28,120,0,1);
INSERT INTO drink VALUES(29,'Simple but satisfying. ',29,120,1,1);
INSERT INTO drink VALUES(30,'Vodka martini with a splash of vermouth and olive juice.',30,120,1,1);
INSERT INTO drink VALUES(31,'This Kickstarter backer drink will want you to take off your shoes and get down to business. ',31,120,1,1);
INSERT INTO drink VALUES(32,'A pleasant zing for your mouth!',32,120,0,1);
INSERT INTO drink VALUES(33,'A great summertime cocktail that''s perfect for the races. ',33,120,1,1);
INSERT INTO drink VALUES(34,'Classically pink.',34,120,'classic','','',1,1);
INSERT INTO drink VALUES(35,'Tastes like an alcoholic and liquid version of an Apple Jolly Rancher.',35,120,0,1);
INSERT INTO drink VALUES(36,'A whiskey drink for the purists. No high fructose corn syrup here!',36,120,1,1);
INSERT INTO drink VALUES(37,'It''s seppoku, but in reverse! More tangy than being a terrorist.',37,120,1,1);
INSERT INTO drink VALUES(38,'The perfect balance between sweet and sour. A refreshing adult lemonade for hot summer nights. ',38,120,1,1);
INSERT INTO drink VALUES(39,'A minty chocolate Kickstarter backer drink. ',39,120,0,1);
INSERT INTO drink VALUES(40,'Gimlet variation that''s perfect for vodka lovers. ',40,120,0,1);
INSERT INTO drink VALUES(41,'Classic gimlet drink with gin and lime juice.',41,120,0,1);
INSERT INTO drink VALUES(42,'Sweet peach and orange juice cocktail for those who can''t handle real booze.',42,120,0,1);
INSERT INTO drink VALUES(43,'A Kickstarter backer drink for those who enjoy tart cocktails when they''re not sucking blood. ',43,120,0,1);
INSERT INTO drink VALUES(44,'A layered drink perfect for lazy days on the beach. ',44,120,1,1);
INSERT INTO drink VALUES(45,'Vodka, lemon juice, and a splash of triple sec make this a tart and refreshing cocktail.',45,120,0,1);
INSERT INTO drink VALUES(46,'Very similar to the SND Margarita, this cocktail features higher end tequila and orange liqueur. It maintains the healthy proportion of tequila and the agave nectar adds depth and richness.',46,120,0,1);
INSERT INTO drink VALUES(47,'A margarita for the real purists who don''t want any of that frufru orange liqueur coming between them and their tequila. Triple sec is often hard to come by in the more remote portions of Mexico so this recipe calls for just lime and a little orange juice, sweetened with a bit of agave syrup.',47,120,1,1);
INSERT INTO drink VALUES(48,'The blend of jalapeno infused tequila and cilantro water makes for a surprisingly savory cocktail.',48,120,0,1);
INSERT INTO drink VALUES(49,'The title really says it all. Similar to the Authentic Margarita, except substituting another fruit juice for the orange; sweetened with simple syrup.',49,120,0,1);
INSERT INTO drink VALUES(50,'Kind of like a White Russian, but with coffee tequila -- it''s really tasty!',50,120,0,1);
INSERT INTO drink VALUES(51,'A Hot Scott and a Buttery Nipple combined will make you want to come right over. ',51,120,0,1);
INSERT INTO drink VALUES(52,'A tart vodka lemon with no sweeteners for the low carb fiends.',52,120,0,1);
INSERT INTO drink VALUES(53,'A potent and tart cocktail that is perfect for whiskey lovers.',53,120,0,0);
INSERT INTO drink VALUES(54,'A simple lemonade with some whiskey to give you a nice kick in the pants. Sweeter than a Snakebite.',54,120,0,1);
INSERT INTO drink VALUES(55,'Tart and strong, this apple will take a bite out of you.',55,120,1,1);
INSERT INTO drink VALUES(56,'A little sweet with your sour.',56,120,0,1);
INSERT INTO drink VALUES(57,'Sweet, long and creamy, kinda like your sweet grandma!',57,120,0,1);
INSERT INTO drink VALUES(58,'Creamy with almonds. Yum!',58,120,1,1);
INSERT INTO drink VALUES(59,'Helps you finish up the back nine. Syrupy and sweet, yet with a unique taste. Has notes of Dr. Pepper. ',59,120,0,1);
INSERT INTO drink VALUES(60,'Make a toast to Winston Churchill with this version of a drink named after his birthplace. ',60,120,0,1);
INSERT INTO drink VALUES(61,'Perfect for those times when you want to kick your glass of port up a notch. ',61,120,0,1);
INSERT INTO drink VALUES(62,'What they drink in Oz. A midori flavored martini with a tart edge.',62,120,0,1);
INSERT INTO drink VALUES(63,'When the first period was so rough that you need to start drinking by the second period. Chocolatey, milky, coffee flavored goodness!',63,120,0,1);
INSERT INTO drink VALUES(64,'Nom. Butterscotch and Kahlua with some milk combine to make a tasty, but not overly sweet cocktail.',64,120,0,1);
INSERT INTO drink VALUES(65,'This brown cow is looking for its brown chicken. Will you help it find its way? Equal parts of milk and kahlua make for a mellow and tasty drink.',65,120,0,1);
INSERT INTO drink VALUES(66,'A tasty milky cocktail. Sweet and smooth, you''ll want to sip these all night. ',66,120,1,1);
INSERT INTO drink VALUES(67,'Ease your pain with this tropical rum based cocktail. ',67,120,0,1);
INSERT INTO drink VALUES(68,'Jimmy Buffet would be proud. ',68,120,1,1);
INSERT INTO drink VALUES(69,'A sweet cocktail with white and dark rum. Very tropical!',69,120,1,1);
INSERT INTO drink VALUES(70,'A light and refreshing Cuban cocktail. ',70,120,0,1);
INSERT INTO drink VALUES(71,'Like the vodka kind, but with more swagger. ',71,120,0,1);
INSERT INTO drink VALUES(72,'A screwdriver in Mexico. ',72,120,0,1);
INSERT INTO drink VALUES(73,'Named after the Greek nymph, this drink will want to make you never want to leave the island. ',73,120,0,1);
INSERT INTO drink VALUES(74,'As sunny as my grandma''s disposition ',74,120,0,1);
INSERT INTO drink VALUES(75,'A twist on the dirty martini. Created by a Kickstarter backer, this cocktail uses pickle instead of olive juice, making for a monster of a drink. ',75,120,0,1);
INSERT INTO drink VALUES(76,'When fuzzy just isn''t cutting it for you, take it to the next level with a shot of vodka. ',76,120,0,1);
INSERT INTO drink VALUES(77,'Perfect for a winter night, top this Kickstarter backer drink with whip cream after dispensing. ',77,120,0,1);
INSERT INTO drink VALUES(78,'This Kickstarter backer drink is perfect for any pitstop. ',78,120,0,1);
INSERT INTO drink VALUES(79,'The dude would approve!',79,120,1,1);
INSERT INTO drink VALUES(80,'A Kickstarter backer drink for all those bacon lovers out there. ',80,120,0,1);
INSERT INTO drink VALUES(81,'The classic combination of OJ and vodka that we all got drunk with when we were in math class.',81,0,1,1);
INSERT INTO drink VALUES(82,'Nothing but baileys... ',82,0,0,0);
INSERT INTO drink VALUES(83,'Like a white Russian, but with Ratafia the Catalonian herb liqueur.',83,0,1,1);
INSERT INTO drink VALUES(84,'Like a normal mudslide, but made with Ratafia instead of Kahlua.',84,0,1,1);
INSERT INTO drink VALUES(85,'Just like the one from Mad Men.',85,100,'classic','','',0,1);
INSERT INTO drink VALUES(86,'The classic cocktail invented in New York City''s Manhattan Club.',86,120,'classic','','',0,1);
INSERT INTO drink VALUES(87,'Floral, slightly sweet, slightly sour.',87,120,'classic','','',0,1);
INSERT INTO drink VALUES(88,'A variation of the Negroni, but with whiskey.',88,120,'classic','','',0,1);
CREATE TABLE drink_booze (
	id INTEGER NOT NULL, 
	drink_id INTEGER NOT NULL, 
	booze_id INTEGER NOT NULL, 
	value INTEGER, 
	unit INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(drink_id) REFERENCES drink (id), 
	FOREIGN KEY(booze_id) REFERENCES booze (id)
);
INSERT INTO drink_booze VALUES(1,1,1,1,1);
INSERT INTO drink_booze VALUES(2,1,2,1,1);
INSERT INTO drink_booze VALUES(3,2,12,1,1);
INSERT INTO drink_booze VALUES(4,2,14,1,1);
INSERT INTO drink_booze VALUES(5,15,1,1,1);
INSERT INTO drink_booze VALUES(6,4,6,25,0);
INSERT INTO drink_booze VALUES(7,4,28,10,0);
INSERT INTO drink_booze VALUES(8,7,6,1,0);
INSERT INTO drink_booze VALUES(9,7,13,1,0);
INSERT INTO drink_booze VALUES(10,14,11,1,0);
INSERT INTO drink_booze VALUES(11,14,12,1,0);
INSERT INTO drink_booze VALUES(12,12,11,1,0);
INSERT INTO drink_booze VALUES(13,12,14,1,0);
INSERT INTO drink_booze VALUES(18,9,7,40,0);
INSERT INTO drink_booze VALUES(19,9,53,10,0);
INSERT INTO drink_booze VALUES(20,9,54,3,0);
INSERT INTO drink_booze VALUES(21,15,11,2,0);
INSERT INTO drink_booze VALUES(22,15,12,4,0);
INSERT INTO drink_booze VALUES(23,5,25,1,0);
INSERT INTO drink_booze VALUES(24,5,12,1,0);
INSERT INTO drink_booze VALUES(25,5,40,1,0);
INSERT INTO drink_booze VALUES(26,16,11,1,0);
INSERT INTO drink_booze VALUES(27,16,1,1,0);
INSERT INTO drink_booze VALUES(28,16,12,1,0);
INSERT INTO drink_booze VALUES(29,2,11,1,0);
INSERT INTO drink_booze VALUES(30,3,5,1,0);
INSERT INTO drink_booze VALUES(33,13,13,1,0);
INSERT INTO drink_booze VALUES(34,13,11,4,0);
INSERT INTO drink_booze VALUES(35,13,12,4,0);
INSERT INTO drink_booze VALUES(36,8,13,1,0);
INSERT INTO drink_booze VALUES(37,8,14,3,0);
INSERT INTO drink_booze VALUES(38,8,11,3,0);
INSERT INTO drink_booze VALUES(39,10,1,1,0);
INSERT INTO drink_booze VALUES(40,10,6,1,0);
INSERT INTO drink_booze VALUES(41,10,12,1,0);
INSERT INTO drink_booze VALUES(42,6,1,2,0);
INSERT INTO drink_booze VALUES(43,6,11,3,0);
INSERT INTO drink_booze VALUES(44,6,12,1,0);
INSERT INTO drink_booze VALUES(45,17,18,15,0);
INSERT INTO drink_booze VALUES(46,17,20,20,0);
INSERT INTO drink_booze VALUES(47,18,2,8,0);
INSERT INTO drink_booze VALUES(48,18,13,1,0);
INSERT INTO drink_booze VALUES(49,19,12,1,0);
INSERT INTO drink_booze VALUES(50,19,11,2,0);
INSERT INTO drink_booze VALUES(51,20,11,1,0);
INSERT INTO drink_booze VALUES(52,20,13,1,0);
INSERT INTO drink_booze VALUES(53,21,12,1,0);
INSERT INTO drink_booze VALUES(54,21,1,2,0);
INSERT INTO drink_booze VALUES(55,22,14,3,0);
INSERT INTO drink_booze VALUES(56,22,12,1,0);
INSERT INTO drink_booze VALUES(57,23,1,6,0);
INSERT INTO drink_booze VALUES(58,23,2,4,0);
INSERT INTO drink_booze VALUES(59,24,2,4,0);
INSERT INTO drink_booze VALUES(60,24,14,3,0);
INSERT INTO drink_booze VALUES(61,25,14,3,0);
INSERT INTO drink_booze VALUES(62,25,11,1,0);
INSERT INTO drink_booze VALUES(65,27,13,1,0);
INSERT INTO drink_booze VALUES(66,27,12,1,0);
INSERT INTO drink_booze VALUES(67,28,52,3,0);
INSERT INTO drink_booze VALUES(68,28,6,4,0);
INSERT INTO drink_booze VALUES(69,29,1,1,1);
INSERT INTO drink_booze VALUES(70,30,1,10,0);
INSERT INTO drink_booze VALUES(71,30,16,1,0);
INSERT INTO drink_booze VALUES(72,30,15,1,0);
INSERT INTO drink_booze VALUES(73,31,1,1,0);
INSERT INTO drink_booze VALUES(74,31,17,1,0);
INSERT INTO drink_booze VALUES(75,32,7,3,0);
INSERT INTO drink_booze VALUES(76,33,19,5,0);
INSERT INTO drink_booze VALUES(77,33,1,2,0);
INSERT INTO drink_booze VALUES(78,32,22,2,0);
INSERT INTO drink_booze VALUES(79,29,8,1,0);
INSERT INTO drink_booze VALUES(80,34,64,5,0);
INSERT INTO drink_booze VALUES(81,34,51,3,0);
INSERT INTO drink_booze VALUES(82,34,28,3,0);
INSERT INTO drink_booze VALUES(83,34,8,2,0);
INSERT INTO drink_booze VALUES(84,35,2,25,0);
INSERT INTO drink_booze VALUES(85,35,1,15,0);
INSERT INTO drink_booze VALUES(87,35,46,8,0);
INSERT INTO drink_booze VALUES(95,37,24,7,0);
INSERT INTO drink_booze VALUES(96,37,1,8,0);
INSERT INTO drink_booze VALUES(97,37,28,5,0);
INSERT INTO drink_booze VALUES(98,38,26,3,0);
INSERT INTO drink_booze VALUES(99,38,46,7,0);
INSERT INTO drink_booze VALUES(100,38,1,6,0);
INSERT INTO drink_booze VALUES(101,39,1,2,0);
INSERT INTO drink_booze VALUES(102,40,1,8,0);
INSERT INTO drink_booze VALUES(103,40,28,2,0);
INSERT INTO drink_booze VALUES(104,41,17,8,0);
INSERT INTO drink_booze VALUES(105,41,28,2,0);
INSERT INTO drink_booze VALUES(106,42,29,8,0);
INSERT INTO drink_booze VALUES(107,42,4,1,0);
INSERT INTO drink_booze VALUES(108,43,55,3,0);
INSERT INTO drink_booze VALUES(109,43,28,1,0);
INSERT INTO drink_booze VALUES(110,43,8,1,0);
INSERT INTO drink_booze VALUES(112,44,6,6,0);
INSERT INTO drink_booze VALUES(113,44,4,12,0);
INSERT INTO drink_booze VALUES(114,44,9,2,0);
INSERT INTO drink_booze VALUES(115,4,24,10,0);
INSERT INTO drink_booze VALUES(116,4,46,2,0);
INSERT INTO drink_booze VALUES(117,45,1,4,0);
INSERT INTO drink_booze VALUES(118,45,26,2,0);
INSERT INTO drink_booze VALUES(119,45,24,1,0);
INSERT INTO drink_booze VALUES(120,46,45,28,0);
INSERT INTO drink_booze VALUES(121,46,28,10,0);
INSERT INTO drink_booze VALUES(122,46,44,20,0);
INSERT INTO drink_booze VALUES(123,46,35,2,0);
INSERT INTO drink_booze VALUES(124,47,6,30,0);
INSERT INTO drink_booze VALUES(125,47,28,15,0);
INSERT INTO drink_booze VALUES(126,47,4,5,0);
INSERT INTO drink_booze VALUES(127,47,35,4,0);
INSERT INTO drink_booze VALUES(128,48,36,30,0);
INSERT INTO drink_booze VALUES(129,48,28,20,0);
INSERT INTO drink_booze VALUES(130,48,37,2,0);
INSERT INTO drink_booze VALUES(131,48,46,2,0);
INSERT INTO drink_booze VALUES(132,49,6,20,0);
INSERT INTO drink_booze VALUES(133,49,28,10,0);
INSERT INTO drink_booze VALUES(134,49,38,10,0);
INSERT INTO drink_booze VALUES(135,49,46,1,0);
INSERT INTO drink_booze VALUES(136,50,39,20,0);
INSERT INTO drink_booze VALUES(137,50,40,10,0);
INSERT INTO drink_booze VALUES(138,50,46,2,0);
INSERT INTO drink_booze VALUES(139,36,26,4,0);
INSERT INTO drink_booze VALUES(140,36,28,3,0);
INSERT INTO drink_booze VALUES(141,36,46,7,0);
INSERT INTO drink_booze VALUES(142,35,26,1,0);
INSERT INTO drink_booze VALUES(143,35,28,1,0);
INSERT INTO drink_booze VALUES(144,36,7,14,0);
INSERT INTO drink_booze VALUES(145,51,14,10,0);
INSERT INTO drink_booze VALUES(146,51,11,10,0);
INSERT INTO drink_booze VALUES(147,51,12,4,0);
INSERT INTO drink_booze VALUES(148,51,13,4,0);
INSERT INTO drink_booze VALUES(149,8,12,1,0);
-- Removed old Cosmo simple syrup (was drink_booze 150, drink 34)
INSERT INTO drink_booze VALUES(151,3,27,2,0);
INSERT INTO drink_booze VALUES(152,52,1,2,0);
INSERT INTO drink_booze VALUES(153,52,26,1,0);
INSERT INTO drink_booze VALUES(154,53,7,3,0);
INSERT INTO drink_booze VALUES(155,53,26,1,0);
INSERT INTO drink_booze VALUES(156,54,7,6,0);
INSERT INTO drink_booze VALUES(157,54,46,4,0);
INSERT INTO drink_booze VALUES(158,54,26,6,0);
INSERT INTO drink_booze VALUES(159,23,8,2,0);
INSERT INTO drink_booze VALUES(161,55,2,5,0);
INSERT INTO drink_booze VALUES(162,55,7,4,0);
INSERT INTO drink_booze VALUES(163,55,8,4,0);
INSERT INTO drink_booze VALUES(164,56,25,15,0);
INSERT INTO drink_booze VALUES(165,56,26,4,0);
INSERT INTO drink_booze VALUES(166,57,11,3,0);
INSERT INTO drink_booze VALUES(167,57,12,1,0);
INSERT INTO drink_booze VALUES(168,57,25,1,0);
INSERT INTO drink_booze VALUES(169,57,14,1,0);
INSERT INTO drink_booze VALUES(170,58,11,1,0);
INSERT INTO drink_booze VALUES(171,58,25,1,0);
INSERT INTO drink_booze VALUES(172,59,25,1,0);
INSERT INTO drink_booze VALUES(173,59,1,1,0);
INSERT INTO drink_booze VALUES(174,59,8,1,0);
INSERT INTO drink_booze VALUES(175,59,47,1,0);
INSERT INTO drink_booze VALUES(183,62,47,8,0);
INSERT INTO drink_booze VALUES(184,62,1,4,0);
INSERT INTO drink_booze VALUES(185,63,12,1,0);
INSERT INTO drink_booze VALUES(186,63,40,1,0);
INSERT INTO drink_booze VALUES(187,63,11,1,0);
INSERT INTO drink_booze VALUES(188,64,12,1,0);
INSERT INTO drink_booze VALUES(189,64,40,2,0);
INSERT INTO drink_booze VALUES(190,64,14,1,0);
INSERT INTO drink_booze VALUES(191,65,40,1,0);
INSERT INTO drink_booze VALUES(192,65,12,1,0);
INSERT INTO drink_booze VALUES(193,66,14,1,0);
INSERT INTO drink_booze VALUES(194,66,40,1,0);
INSERT INTO drink_booze VALUES(195,67,5,3,0);
INSERT INTO drink_booze VALUES(196,67,27,4,0);
INSERT INTO drink_booze VALUES(197,67,48,1,0);
INSERT INTO drink_booze VALUES(198,67,4,1,0);
INSERT INTO drink_booze VALUES(199,68,48,2,0);
INSERT INTO drink_booze VALUES(200,68,27,3,0);
INSERT INTO drink_booze VALUES(201,68,21,1,0);
INSERT INTO drink_booze VALUES(202,69,21,1,0);
INSERT INTO drink_booze VALUES(203,69,5,1,0);
INSERT INTO drink_booze VALUES(204,69,9,1,0);
INSERT INTO drink_booze VALUES(205,69,4,2,0);
INSERT INTO drink_booze VALUES(206,69,27,2,0);
INSERT INTO drink_booze VALUES(207,70,21,3,0);
INSERT INTO drink_booze VALUES(208,70,48,7,0);
INSERT INTO drink_booze VALUES(209,71,21,2,0);
INSERT INTO drink_booze VALUES(210,71,4,5,0);
INSERT INTO drink_booze VALUES(211,72,6,1,0);
INSERT INTO drink_booze VALUES(212,72,4,3,0);
INSERT INTO drink_booze VALUES(213,73,27,8,0);
INSERT INTO drink_booze VALUES(214,73,21,4,0);
INSERT INTO drink_booze VALUES(215,73,9,1,0);
INSERT INTO drink_booze VALUES(216,74,6,2,0);
INSERT INTO drink_booze VALUES(217,74,4,2,0);
INSERT INTO drink_booze VALUES(218,74,27,2,0);
INSERT INTO drink_booze VALUES(219,74,9,1,0);
INSERT INTO drink_booze VALUES(220,56,46,2,0);
INSERT INTO drink_booze VALUES(221,62,24,1,0);
INSERT INTO drink_booze VALUES(222,26,47,6,0);
INSERT INTO drink_booze VALUES(223,26,8,5,0);
INSERT INTO drink_booze VALUES(224,26,28,2,0);
INSERT INTO drink_booze VALUES(225,26,24,1,0);
INSERT INTO drink_booze VALUES(226,26,46,1,0);
INSERT INTO drink_booze VALUES(227,40,46,2,0);
INSERT INTO drink_booze VALUES(228,41,46,2,0);
INSERT INTO drink_booze VALUES(229,17,23,5,0);
INSERT INTO drink_booze VALUES(230,39,33,1,0);
INSERT INTO drink_booze VALUES(231,39,49,1,0);
INSERT INTO drink_booze VALUES(232,75,1,10,0);
INSERT INTO drink_booze VALUES(233,75,16,1,0);
INSERT INTO drink_booze VALUES(234,75,57,1,0);
INSERT INTO drink_booze VALUES(235,61,18,32,0);
INSERT INTO drink_booze VALUES(236,61,23,1,0);
INSERT INTO drink_booze VALUES(237,31,21,1,0);
INSERT INTO drink_booze VALUES(238,31,31,2,0);
INSERT INTO drink_booze VALUES(239,31,24,1,0);
INSERT INTO drink_booze VALUES(240,31,50,2,0);
INSERT INTO drink_booze VALUES(241,60,1,6,0);
INSERT INTO drink_booze VALUES(242,60,12,3,0);
INSERT INTO drink_booze VALUES(243,60,4,3,0);
INSERT INTO drink_booze VALUES(244,28,51,2,0);
INSERT INTO drink_booze VALUES(245,28,22,10,0);
INSERT INTO drink_booze VALUES(246,9,56,1,0);
INSERT INTO drink_booze VALUES(247,76,1,3,0);
INSERT INTO drink_booze VALUES(248,76,29,3,0);
INSERT INTO drink_booze VALUES(249,76,4,20,0);
INSERT INTO drink_booze VALUES(250,77,12,1,0);
INSERT INTO drink_booze VALUES(251,77,1,1,0);
INSERT INTO drink_booze VALUES(252,77,40,1,0);
INSERT INTO drink_booze VALUES(253,78,31,20,0);
INSERT INTO drink_booze VALUES(254,78,51,5,0);
INSERT INTO drink_booze VALUES(255,78,28,1,0);
INSERT INTO drink_booze VALUES(256,78,4,2,0);
INSERT INTO drink_booze VALUES(257,78,8,2,0);
INSERT INTO drink_booze VALUES(258,79,1,5,0);
INSERT INTO drink_booze VALUES(259,79,12,2,0);
INSERT INTO drink_booze VALUES(260,79,40,3,0);
INSERT INTO drink_booze VALUES(261,80,58,2,0);
INSERT INTO drink_booze VALUES(262,80,28,1,0);
INSERT INTO drink_booze VALUES(263,81,4,2,0);
INSERT INTO drink_booze VALUES(264,81,1,1,0);
INSERT INTO drink_booze VALUES(265,82,11,1,0);
INSERT INTO drink_booze VALUES(266,83,59,2,0);
INSERT INTO drink_booze VALUES(267,83,40,3,0);
INSERT INTO drink_booze VALUES(268,83,1,5,0);
INSERT INTO drink_booze VALUES(269,84,59,2,0);
INSERT INTO drink_booze VALUES(270,84,11,2,0);
INSERT INTO drink_booze VALUES(271,84,1,2,0);
INSERT INTO drink_booze VALUES(272,84,44,1,0);
-- Old Fashioned: Bourbon 6, Simple Syrup 1, Bitters 0.5 (use 1 as int)
INSERT INTO drink_booze VALUES(273,85,65,6,0);
INSERT INTO drink_booze VALUES(274,85,46,1,0);
INSERT INTO drink_booze VALUES(275,85,56,1,0);
-- Manhattan: Whiskey 4, Sweet Vermouth 2, Bitters 1
INSERT INTO drink_booze VALUES(276,86,7,4,0);
INSERT INTO drink_booze VALUES(277,86,60,2,0);
INSERT INTO drink_booze VALUES(278,86,56,1,0);
-- Aviation: Gin 6, Maraschino 1, Lemon 2, Crème de Violette 1
INSERT INTO drink_booze VALUES(279,87,17,6,0);
INSERT INTO drink_booze VALUES(280,87,62,1,0);
INSERT INTO drink_booze VALUES(281,87,26,2,0);
INSERT INTO drink_booze VALUES(282,87,63,1,0);
-- Boulevardier: Whiskey 3, Sweet Vermouth 2, Campari 2
INSERT INTO drink_booze VALUES(283,88,7,3,0);
INSERT INTO drink_booze VALUES(284,88,60,2,0);
INSERT INTO drink_booze VALUES(285,88,61,2,0);
CREATE TABLE dispenser (
	id INTEGER NOT NULL, 
	booze_id INTEGER NOT NULL, actual integer default 0, out INTEGER DEFAULT 0, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booze_id) REFERENCES booze (id)
);
INSERT INTO dispenser VALUES(1,1,60,0);
INSERT INTO dispenser VALUES(2,12,60,0);
INSERT INTO dispenser VALUES(3,11,60,0);
INSERT INTO dispenser VALUES(4,4,60,0);
INSERT INTO dispenser VALUES(5,8,60,0);
INSERT INTO dispenser VALUES(6,14,60,0);
INSERT INTO dispenser VALUES(7,2,60,0);
INSERT INTO dispenser VALUES(8,26,60,0);
INSERT INTO dispenser VALUES(9,46,60,0);
INSERT INTO dispenser VALUES(10,28,60,0);
INSERT INTO dispenser VALUES(11,25,60,0);
INSERT INTO dispenser VALUES(12,47,60,0);
INSERT INTO dispenser VALUES(13,40,60,0);
INSERT INTO dispenser VALUES(14,24,60,0);
INSERT INTO dispenser VALUES(15,7,60,0);
CREATE TABLE wanted_drink_list (drink_id integer);
INSERT INTO wanted_drink_list VALUES(1);
INSERT INTO wanted_drink_list VALUES(28);
INSERT INTO wanted_drink_list VALUES(29);
INSERT INTO wanted_drink_list VALUES(31);
INSERT INTO wanted_drink_list VALUES(32);
INSERT INTO wanted_drink_list VALUES(33);
INSERT INTO wanted_drink_list VALUES(34);
INSERT INTO wanted_drink_list VALUES(36);
INSERT INTO wanted_drink_list VALUES(40);
INSERT INTO wanted_drink_list VALUES(41);
INSERT INTO wanted_drink_list VALUES(37);
INSERT INTO wanted_drink_list VALUES(24);
INSERT INTO wanted_drink_list VALUES(12);
INSERT INTO wanted_drink_list VALUES(16);
CREATE TABLE booze_group (
	id INTEGER NOT NULL, 
	abstract_booze_id INTEGER NOT NULL, 
	name TEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(abstract_booze_id) REFERENCES booze (id)
);
CREATE TABLE booze_group_booze (
	id INTEGER NOT NULL, 
	booze_group_id INTEGER NOT NULL, 
	booze_id INTEGER NOT NULL, 
	sequence INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booze_group_id) REFERENCES booze_group (id), 
	FOREIGN KEY(booze_id) REFERENCES booze (id)
);
INSERT INTO booze_group_booze VALUES(1,1,31,10);
INSERT INTO booze_group_booze VALUES(2,1,32,1);
INSERT INTO booze_group_booze VALUES(3,1,41,3);
INSERT INTO booze_group_booze VALUES(4,1,42,4);
INSERT INTO booze_group_booze VALUES(5,1,33,3);
CREATE TABLE custom_drink (
	id INTEGER NOT NULL, 
	drink_id INTEGER NOT NULL, 
	name TEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(drink_id) REFERENCES drink (id)
);
INSERT INTO custom_drink VALUES(2,47,'margarita');
INSERT INTO custom_drink VALUES(3,49,'margarita');
CREATE TABLE custom_drink_booze (
	id INTEGER NOT NULL, 
	booze_id INTEGER NOT NULL, 
	custom_drink_id INTEGER NOT NULL, 
	type INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booze_id) REFERENCES booze (id), 
	FOREIGN KEY(custom_drink_id) REFERENCES custom_drink (id)
);
INSERT INTO custom_drink_booze VALUES(1,24,1,1);
INSERT INTO custom_drink_booze VALUES(2,25,1,1);
INSERT INTO custom_drink_booze VALUES(3,28,1,2);
INSERT INTO custom_drink_booze VALUES(4,30,1,3);
CREATE TABLE drink_log (
id INTEGER NOT NULL, 
drink_id INTEGER NOT NULL, 
time INTEGER NOT NULL, 
size INTEGER NOT NULL, 
PRIMARY KEY (id), 
FOREIGN KEY(drink_id) REFERENCES drink (id)
);
CREATE TABLE version (
   schema INTEGER
);
INSERT INTO version VALUES(1);
CREATE TABLE option (
	id INTEGER NOT NULL, 
	"key" TEXT NOT NULL, 
	value TEXT, 
	PRIMARY KEY (id)
);
INSERT INTO option VALUES(1,'shot_size','30');
INSERT INTO option VALUES(2,'show_size','1');
INSERT INTO option VALUES(3,'strength_steps','2');
INSERT INTO option VALUES(4,'login_passwd','boozemeup');
INSERT INTO option VALUES(5,'metric','0');
INSERT INTO option VALUES(6,'show_strength','1');
INSERT INTO option VALUES(7,'taster_size','30');
INSERT INTO option VALUES(8,'show_taster','1');
INSERT INTO option VALUES(9,'use_shotbot_ui','1');
INSERT INTO option VALUES(10,'must_login_to_dispense','0');
INSERT INTO option VALUES(11,'use_liquid_level_sensors','0');
INSERT INTO option VALUES(12,'drink_size','150');
INSERT INTO option VALUES(13,'login_name','bartendro');
INSERT INTO option VALUES(14,'test_dispense_ml','10');
INSERT INTO option VALUES(15,'show_feeling_lucky','1');
INSERT INTO option VALUES(16,'turbo_mode','0');
CREATE TABLE shot_log (
	id INTEGER NOT NULL, 
	booze_id INTEGER NOT NULL, 
	time INTEGER NOT NULL, 
	size INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(booze_id) REFERENCES booze (id)
);
CREATE INDEX booze_name_ndx ON booze (name);
CREATE INDEX options_key_ndx ON option ("key");
COMMIT;
