<template>
	<Drawer :visible="visible" position="right" header="Help" class="help-drawer" style="width:min(30rem, 95vw)" data-testid="help"
		@update:visible="(v: boolean) => emit('update:visible', v)">
		<p class="intro">
			eInk Billboard shows pictures and pages on an e-Ink panel. You say <b>what</b> to show and <b>when</b>; the device does the rest, by itself, all day.
		</p>

		<Accordion v-model:value="open" multiple>
			<AccordionPanel value="start">
				<AccordionHeader>First steps</AccordionHeader>
				<AccordionContent>
					<ol>
						<li><b>Settings, System:</b> set the device's <b>Location</b> and time zone. Weather, maps and the clock use them. <b>Weather Provider</b> says where the weather comes from; left empty, it is the one that is set up (Open-Meteo, which needs no key; with OpenWeatherMap's key set too, choose one). <b>Units</b> are the weather's: Automatic means miles and Fahrenheit in US time zones, kilometres and Celsius elsewhere, and the temperature and the wind speed can each be given a unit of their own (Celsius with miles per hour, say). To find a place, type its address and press <i class="mi mi-search" aria-hidden="true"></i> Search (or Enter), then choose it from the list; or click the map. The <i class="mi mi-wifi" aria-hidden="true"></i> button beside the map finds a rough position from the device's internet address; nothing is saved until you press Save.</li>
						<li><b>Settings, Display:</b> choose the panel you have, and its orientation.</li>
						<li><b>Playlist:</b> make a playlist and add <b>tracks</b>. A track is one page or picture and how long it stays. Save the playlist: nothing reaches the panel until it is saved, and leaving it with changes not saved asks first.</li>
						<li>The weather works without a key (from Open-Meteo). If a track needs a key (maps, comics, AI pictures, or OpenWeatherMap's weather), add it under <b>Settings, Providers</b>. Each key has a <b>Test</b> button and a link to where you get one.</li>
					</ol>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="pages">
				<AccordionHeader>The pages</AccordionHeader>
				<AccordionContent>
					<dl>
						<dt><i class="mi mi-home" aria-hidden="true"></i> Home</dt>
						<dd>The panel at a glance: the latest thing the device did, with how long ago (a problem from the last hour comes first, in red; click it to see it in the System page's Activity), then the <b>Playlist</b> panel with play, stop and next, <b>Now showing</b> and <b>Recently shown</b>, as on the System page. A device with no playlist yet opens on the Playlist page instead. The menu's Home, or the name in the header, comes back here.</dd>
						<dt><i class="mi mi-schedule" aria-hidden="true"></i> Schedule</dt>
						<dd>Timer tasks: things that happen at a time of day, such as a priority message for ten minutes at 8:00, or an overlay (the date, the weather) drawn over the picture. Shown as a day, a week or a list; click a task to change it. <b>Run now</b> in the list starts a task that is on, to see what it does. Closing it with changes not saved asks first (Cancel closes without saving).</dd>
						<dt><i class="mi mi-play-arrow" aria-hidden="true"></i> Playlist</dt>
						<dd>The tracks that play one after another, round and round. You can keep several playlists.</dd>
						<dt><i class="mi mi-photo-library" aria-hidden="true"></i> Gallery</dt>
						<dd>The pictures the device keeps to show again (see Gallery under Sources: pictures). Click one to see it full screen, then click it to see it at its own size, and again to fit it; the arrows go to the next one. <i class="mi mi-keep" aria-hidden="true"></i> <b>Pin</b> a picture to keep it when the Gallery is full, <i class="mi mi-delete" aria-hidden="true"></i> remove it, and <b>Add pictures</b> from the computer or phone you are on (PNG, JPEG, GIF or WEBP, at most 10 MB each). <b>Recently shown</b> is what the panel showed lately, as on the System page: <i class="mi mi-add-photo-alternate" aria-hidden="true"></i> saves one to the Gallery. A slide made from a picture (a painting, a picture of the day, a comic cover, a picture from a web address) is saved as that picture, before it was fitted to the panel; anything else as the panel showed it. In a picture's full-size view, <b>Save as shown</b> keeps the panel's picture instead, with its overlays.</dd>
						<dt><i class="mi mi-desktop-windows" aria-hidden="true"></i> System</dt>
						<dd>How the device is (the header says it on every page: Running, Starting or Problem, or Offline when the page cannot reach the device; click it to come here): whether its parts started and the latest problems, the machine (load, memory, how long it and the app have been up), a Raspberry Pi's temperature, fan and power warnings, the <b>Resources</b> the app holds (processes against the device's limit, ended processes not cleaned up, threads, open files, the network connections (the <b>app</b>'s own: its web server and each open page; <b>outbound</b>: the ones it opened to other hosts, and those still <b>closing</b>), and how each has grown per day since the app settled: a count that keeps growing is a leak, and turns yellow before it reaches its limit), the storage by plugin and data source, and the <b>API usage</b> of each service (click a card's title to open or close it; Resources, Storage and API usage start closed, with a line that sums them up). On the right, live: <b>Now showing</b> (what the panel shows, with the layers it is made of; click for full size), <b>Recently shown</b> and <b>Activity</b> (filter it by source, or show only problems). The <b>Playlist</b> panel has play, stop and next, with the playlist's tracks and the one playing; the toolbar has Back up, Restore and the device password.</dd>
						<dt><i class="mi mi-settings" aria-hidden="true"></i> Settings</dt>
						<dd>The device (System, Display, Theme, GPIO for push buttons), the plugins, the data sources (what makes a page or an overlay) and the providers (where their data comes from, with the keys), each with its own settings.</dd>
					</dl>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="layers">
				<AccordionHeader>How a picture gets on the panel</AccordionHeader>
				<AccordionContent>
					<p>A <b>data source</b> makes the content (a comic, the weather, a map, your own pictures, a web address). A <b>plugin</b> decides how it is shown (a slide show, a priority message, an overlay). A page is drawn on a <b>layer</b>, back to front:</p>
					<ol>
						<li><b>Background</b>: the playlist's pictures. <b>Overlays</b> (clock, weather, reminders) are drawn only over a background page.</li>
						<li><b>Foreground</b>: pages with text that must not be covered (a comic, a calendar, a map). They hide the overlays while they show.</li>
						<li><b>Priority</b>: a timer task's message, which takes the panel for its minutes and then gives it back.</li>
					</ol>
					<p>An e-Ink panel is slow: it rests after each refresh, so a change can take a little while to appear.</p>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="play">
				<AccordionHeader>Play, stop and next</AccordionHeader>
				<AccordionContent>
					<p>On the <b>Playlist</b> panel (on Home and on the System page), which shows the playlist that is playing and marks the track on the panel, <b>Stop</b> holds the panel as it is (timer tasks keep running) and <b>Play</b> carries on. <b>Next</b> skips to the following track. A button wired to the device can do the same.</p>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="keys">
				<AccordionHeader>API keys and costs</AccordionHeader>
				<AccordionContent>
					<p>Some providers need a key from their service (<b>Settings, Providers</b>): OpenWeatherMap, Comic Vine, Thunderforest (maps), Transitland (transit), OpenAI and Google AI (generated pictures). Most have a free plan; generated pictures are paid by use. Keys are kept on the device, are never shown again (a field shows only stars), and are sent only to their own service.</p>
					<p>Downloads are kept for a while (see each data source's <b>Keep</b> settings), so a free plan's quota goes a long way. The System page shows how much each source keeps, and under <b>API usage</b> how many calls each service has been asked for (today, this week, this month), how many failed, and how much the cache spared. Closed, each source is a row of pills (<b>calls</b>, <b>failed</b> when some did, <b>cache</b> and <b>quota</b> when you set one); open, the pills under its table are what the service answered this month, by status: green for 2xx, blue for 3xx, orange for 4xx, red for 5xx or no answer at all. Only you know your plan: enter the calls it allows in a month as the source's <b>Monthly Quota</b> (Settings, Providers or Data Sources) and the day it starts counting again as <b>Quota Resets On</b>, and the card shows this period's calls as a bar against it, with a warning in words from 80% and a stronger one when the quota is used up. The service is never asked for it. Once the quota is used, the source stops calling its service until the period resets and uses what it kept, however old (a map, a picture, an answer); a source with nothing kept shows its error page, which says when it asks again. Raising the quota takes effect within half a minute, and the System page's Activity says when a source reaches its quota.</p>
					<p>Under each source, the calls by the service's answer: <code>200</code> is fine, <code>401</code> a key refused, <code>429</code> too many requests (and when it last said so); <code>timeout</code>, <code>connect</code> or <code>tls</code> means the service was not reached. Only counts are kept, never an address or a key.</p>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="providers">
				<AccordionHeader>Providers: where the data comes from</AccordionHeader>
				<AccordionContent>
					<p>A provider fetches data and draws nothing; the data sources that make pages and overlays ask it. Each is in <b>Settings, Providers</b> with its key and how long its answers are kept, shared by every page and overlay that uses it. A data source that needs a kind of data (the weather, calendar events) takes it from the device's provider of that kind: <b>Weather Provider</b> and <b>Calendar Provider</b> in <b>Settings, System</b>, or, left empty, the one that is set up. A provider that is not set up yet says so there.</p>
					<dl>
						<dt>Open-Meteo</dt>
						<dd>The weather, with no key: free for non-commercial use such as this, and set up as installed, so a new device has weather at once. Its credit is on the Weather pages and under Credits, below. No place name: the page's heading is its title, or "Weather".</dd>
						<dt>OpenWeatherMap</dt>
						<dd>The weather too, with a key: when both are set up, choose one as <b>Weather Provider</b> in <b>Settings, System</b>. A free key will do; a new one can take a couple of hours to start working, and until then the pages say it was refused.</dd>
						<dt>Calendar Sources</dt>
						<dd>Calendar events, for the Calendar pages and the Reminder Overlay: iCal links, CalDAV servers, Google and Microsoft accounts, and holidays (see Calendars).</dd>
						<dt>OpenAI, Google AI</dt>
						<dd>Text and pictures for the Generated Image and the Weather Visualizer: each holds its key and the models it may use, and its text and image parts are chosen in a task.</dd>
						<dt>Comic Vine, Thunderforest</dt>
						<dd>The comic covers and the maps, each for its own data source, with a free key.</dd>
						<dt>Transitland</dt>
						<dd>Transit departures and service alerts, for the Departure Board, with your own free key (non-commercial use; 5,000 calls a month). <b>My Stops</b> are the stops the boards can show, each under a name: choose a stop from those near the device's <b>Location</b>, or find one farther away (up to 10 km) by typing part of its name, or its key, in the row's search box and pressing Enter or Search (<b>Test</b> says its name), how many minutes you walk to it, and optionally <b>Only Routes</b> (names separated by commas). Departures are kept at least 15 minutes, so the free plan lasts: a stop shown around the clock is about 3,000 calls a month. The boards' refreshes stop at the <b>Routine Share</b> of the quota (80%), so choosing and testing stops still work. Its credit is on every board and under Credits, below.</dd>
					</dl>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="plugins">
				<AccordionHeader>Plugins: how a source is shown</AccordionHeader>
				<AccordionContent>
					<dl>
						<dt>Slide Show (a playlist track)</dt>
						<dd>Shows its data source's pages, each for <b>Slide Duration</b>, up to <b>Max Slides</b> for a source with several. A feed or folder is a list: with <b>continue</b> each visit goes on where the last stopped, and the list is fetched again when used up or after <b>Fetch Again After</b> hours; <b>restart</b> takes a new list every visit. <b>Show As</b>: <b>auto</b> (a text page covers everything, a picture is a background), <b>background</b> (overlays are drawn on it), <b>blend</b> (washes over the page before it) or <b>override</b>.</dd>
						<dt>Priority Update (a timer task)</dt>
						<dd>Takes the panel for its minutes, then gives it back; the playlist keeps running underneath. <b>Show As</b> <b>priority</b> covers the whole screen, <b>blend</b> washes over what the playlist shows. Several queue up. A clock on the hour for a minute is one.</dd>
						<dt>Overlay (a timer task)</dt>
						<dd>Draws an overlay source in one of six <b>zones</b> (three across the top, three across the bottom) until its next run replaces it; when the source has nothing to show, the overlay is taken down. <b>Outline</b> (0 to 1) sets how wide the outline around the text is. Overlays are not kept across a restart, so trigger the task on startup too: the date in <code>top-right</code>, on startup and every day at 0:00, is a good first one.</dd>
						<dd>Both have an <b>Output Cue</b> section: choose one of the GPIO settings' <b>Outputs</b> and a <b>Cue</b> (the <b>Bell</b> first), and it plays once each time the task runs, so a calendar reminder can chime or buzz as its page goes to the panel. The quiet hours keep it still.</dd>
						<dt>Clock Chime (a timer task)</dt>
						<dd>Chimes and strikes like a grandfather clock on an output, and draws nothing. What it plays comes from the time it wakes at, to the nearest quarter hour, so the trigger chooses: hourly at minute 0 for the hours only, or at minutes 0, 15, 30 and 45 for the quarters too. With <b>Chimes</b> <b>westminster</b> it plays the Westminster quarters (one change at a quarter past, two at half past, three at a quarter to, all four before the hour). With <b>none</b> it plays only strikes, and one strike at half past if <b>Strike Half Hours</b> is on. <b>Strike the Hour</b> rings the bell the hour's count, 1 to 12. <b>Silent From</b> and <b>Silent To</b> are its own night silence (22 to 7, say), and the GPIO settings' quiet hours apply too. A sound card plays the tune; an LED or the haptic motor plays its rhythm.</dd>
					</dl>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="pictures">
				<AccordionHeader>Sources: pictures</AccordionHeader>
				<AccordionContent>
					<p>A picture is a background page: overlays may be drawn on it. One whose shape is not the panel's is shown whole on a blurred margin of itself.</p>
					<dl>
						<dt>Gallery</dt>
						<dd>The pictures worth keeping, kept on the device and shown again in a Slide Show (newest first or at random, or only the pinned ones). A Generated Image and a Weather Visualizer each put what they draw here, unless the task's <b>Keep in the Gallery</b> is off, so a picture you paid for once can be shown again for nothing. Its settings say how many pictures and how many MB it keeps (200 and 512 MB); past either, the oldest that is not pinned goes. The pictures are not in a backup.</dd>
						<dt>Image Folder</dt>
						<dd>Your own pictures. List folders (a name and a path on the device) in its settings; a track picks one by name and shows it picture by picture.</dd>
						<dt>Image from a Web Address</dt>
						<dd>One picture fetched every time it is shown: a camera snapshot, a chart, a weather map. <b>Test</b> fetches it and says its size and format. PNG, JPEG, GIF or WEBP, at most 10 MB; <b>Shrink to Fit</b> shows it whole. Addresses on the device itself are refused.</dd>
						<dt>Wikipedia Picture of the Day</dt>
						<dd>Today's, a day you choose, or a random day.</dd>
						<dt>NASA Picture of the Day</dt>
						<dd>NASA's Astronomy Picture of the Day: today's (or the latest picture when today's is a video), a day you choose, or a random day since 1995. No key needed.</dd>
						<dt>Museum Art</dt>
						<dd>Works from a museum's open collection: the Art Institute of Chicago, The Met or the Cleveland Museum of Art. Only works the museum marks public domain are shown. <b>Search</b> narrows them (an artist, a title, a subject); empty shows any work. The Met can also be narrowed to one <b>Department</b>. A track shows a random handful, one per page, and does not repeat one until it has shown them all. <b>Show Caption</b> writes the title, artist, date and museum on the picture, outlined as the overlays are. With the caption a work is a foreground page, so no overlay covers it; without it, a background page that overlays may draw on (Show As <b>auto</b>). No key needed.</dd>
						<dt>Generated Image</dt>
						<dd>Drawn by an AI model from your prompt, which a text model can rewrite first so no two are alike. Its <b>Image Source</b> draws and its <b>Text Source</b> rewrites; each is OpenAI's or Google's, and they can be mixed, each with its own fields (model, quality). The keys are under <b>Settings, Providers</b>, OpenAI or Google AI (<b>Test</b> says which models the key may use; a Google key is an AI Studio key starting with <code>AQ.</code>). The newest models draw in the panel's shape. Paid by use: see API usage on the System page.</dd>
						<dt>Weather Visualizer</dt>
						<dd>A Generated Image whose prompt talks about the weather where the device is: fields such as <code>{temp}</code>, <code>{condition}</code>, <code>{daypart}</code> or <code>{season}</code> are filled from the device's weather provider, and the form lists the ones it knows. Needs a weather provider and an AI provider. A field that is not known drops out and the picture is still drawn; write the prompt so it reads without any one of them.</dd>
						<dt>Master Prompts</dt>
						<dd>Settings, Master Prompts: the instructions the Generated Image gives its text model and the picture instructions it adds for the panel. <b>Restore default</b> puts one back in the form, <b>Restore defaults</b> all of them; nothing is saved until you save. <code v-pre>{{</code> and <code v-pre>}}</code> write a brace.</dd>
					</dl>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="source-pages">
				<AccordionHeader>Sources: pages</AccordionHeader>
				<AccordionContent>
					<p>A page with text covers the overlays while it shows.</p>
					<dl>
						<dt>Weather</dt>
						<dd>The weather at the device's <b>Location</b> (Settings, System), from the device's weather provider: <b>now</b>, the next day in three-hour steps (<b>hours</b>), the next five <b>days</b>, a page per view. Needs a weather provider (see Providers); the units are in <b>Settings, System</b>.</dd>
						<dt>Calendar</dt>
						<dd>The <b>month</b>, the coming <b>weeks</b> as continuous rows, or an <b>agenda</b> of the coming days, from the device's calendar provider, the Calendar Sources (see Calendars). Whether weeks start on Monday or Sunday, and the week numbers, are its own settings (<b>Settings, Data Sources, Calendar</b>).</dd>
						<dt>RSS Feed</dt>
						<dd>A feed's stories, one page each, newest first. List feeds (a name and an address) in its settings and pick one by name; <b>Include Images</b> adds a story's picture.</dd>
						<dt>Comic</dt>
						<dd>The latest strips of a web comic (XKCD, SMBC, Dinosaur Comics, ...), with the title and caption when <b>Show Caption</b> is on.</dd>
						<dt>Comic Vine Covers</dt>
						<dd>The covers of a comic series, in a random order. The free key is in <b>Settings, Providers, Comic Vine</b>; <b>Test</b> on the series says which one the search matches (the first match is used). Comic Vine limits requests an hour.</dd>
						<dt>Newspaper Picture of the Day</dt>
						<dd>Today's front page of the newspaper you choose: type part of its name, its city or its code in the search box beside the choice, press Enter or Search, then pick it from the list.</dd>
						<dt>Thunderforest Map</dt>
						<dd>A map of a place (kept in its settings, chosen on the map picker) or of the device's location, in a <b>style</b> (<b>transport</b> shows the bus and rail lines; not live transit) and a <b>zoom</b>. The free key is in <b>Settings, Providers, Thunderforest</b>; a map is kept for a week, since the free plan has a monthly quota.</dd>
						<dt>Departure Board</dt>
						<dd>The next departures from one of <b>My Stops</b> (Settings, Providers, Transitland): the time, ● with the delay (<b>+2</b>) when it is live or ○ when it is the timetable's, the route and where it goes, the platform at a station, and the most severe service alert. Not a real-time display: the times are clock times, the footer says <b>as of</b> when Transitland was asked, and a departure you could no longer catch, counting your walk, is left out. A cancelled trip is struck out. Until the device's clock is set it says it is waiting for it.</dd>
						<dt>Next Departure</dt>
						<dd>An <b>Overlay</b> task: the next departures from one of <b>My Stops</b> in a zone, a line per route and destination, "23 Downtown 12:07 · 12:20" (<b>Times per Line</b>, two by default, so a refresh just after one leaves still shows one). <b>Times</b> are clock times, never a countdown (which would be wrong a minute after the refresh): <b>clock</b>, when it leaves; <b>leave-by</b>, when to leave for it, your walk taken off. <b>~</b> marks a timetable time and <b>+3</b> a live one that is late. It shares the Departure Board's kept answer for the stop, and comes off when there is nothing left you could catch.</dd>
						<dt>Service Alerts</dt>
						<dd>The service alerts in force for your stops (none chosen: all of <b>My Stops</b>), the most severe first: as an <b>Overlay</b> task in a zone, taken off when there are none, or as a page in a Slide Show (each alert's severity as a word, the routes it is about, until when, and its description). <b>Severity</b> leaves out the lesser ones. A stop's own alerts come with its departures, so a Departure Board of the same stop shares the call; <b>Route Alerts</b> also shows the alerts of every route that serves the stop, one more call per stop (kept for <b>Keep Route Alerts</b>, 30 minutes), so leave it off unless you need it.</dd>
						<dt>Alert Takeover</dt>
						<dd>A <b>Priority Update</b> task (every 15 to 30 minutes) that takes the panel with the Service Alerts page when an alert you care about comes into force for your stops, and does nothing otherwise. <b>Severity</b> is the least severe that counts (<b>severe</b> by default); <b>Effects</b>, when chosen, narrows it to alerts such as <b>no_service</b> or <b>detour</b>. Each alert is shown once while it is in force, however often the task runs, and again only if it ends and comes back (after a restart, an alert in force is shown once more). It shares the kept answers of your stops, so it costs no more calls than a board of them.</dd>
						<dt>Sun and Moon</dt>
						<dd>Worked out on the device for its <b>Location</b> (Settings, System), with no internet or key. <b>today</b>: sunrise, sunset, the day's length and its change since yesterday with a line of the week around today, the moon's phase, its rise and set and the next full and new moons, and a timeline of the day from midnight to midnight with dawn, sunrise, noon, sunset, dusk and the moon's rise and set. <b>arc</b>: the sky as the device sees it, the compass points along the horizon, the sun's path today and the moon's, and where each is when it is up. <b>Twilight</b> says when dawn begins and dusk ends (civil, nautical, astronomical). Near the poles a day may have no sunrise or sunset, and the page says so.</dd>
						<dt>System Status</dt>
						<dd>How the device is, like the System page's Device card (its Machine row): the processor, memory and disk with gauges, a Raspberry Pi's temperature, and how long the machine and the app have been up. Choose which <b>readings</b> to show; a reading the machine cannot give (a container, Windows) is left out. A reading that is too high is marked with a word in a box, <b>High</b> for a Raspberry Pi at or over the <b>temperature limit</b> (<b>Throttled</b> when its firmware is holding it back) and <b>Low space</b> for a disk as full as the <b>disk warning</b>. Read on the device: no internet or key, and no host name, address or path is drawn. Also usable as a Priority Update.</dd>
						<dt>Clock, Countdown, Year Progress</dt>
						<dd>A clock face, the days to a date you choose, and how far through the year it is. Also usable as a Priority Update.</dd>
					</dl>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="overlays">
				<AccordionHeader>Sources: overlays</AccordionHeader>
				<AccordionContent>
					<p>Overlay text is outlined in the theme's outline color and uses the theme's overlay font. Overlays show only over a background page with nothing above it.</p>
					<dl>
						<dt>Today</dt>
						<dd>The date (<b>long</b>, <b>full</b>, <b>short</b>, <b>numeric</b>, or a pattern of your own), the weekday highlighted.</dd>
						<dt>Weather Overlay</dt>
						<dd><b>now</b> (the temperature and the sky), <b>today</b> (the high, the low, the chance of rain) or <b>outlook</b> (the next three days). Needs a weather provider (see Providers).</dd>
						<dt>Sun and Moon Overlay</dt>
						<dd><b>sun</b> (today's sunrise and sunset), <b>daylight</b> (the day's length and its change since yesterday) or <b>moon</b> (its phase and how much is lit, drawn at its phase), for the device's <b>Location</b>. No internet or key.</dd>
						<dt>Reminder Overlay</dt>
						<dd>The events on now or starting within the task's window, nearest first, from the device's calendar provider (the Calendar Sources). Nothing in the window takes it down. A calendar edit shows once the kept answer expires (15 minutes by default).</dd>
					</dl>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="calendar">
				<AccordionHeader>Calendars</AccordionHeader>
				<AccordionContent>
					<p>The calendars are listed in <b>Settings, Providers, Calendar Sources</b>, which every calendar page and Reminder Overlay reads (<b>Calendar Provider</b> in Settings, System says which, when there is more than one); a track or overlay chooses which to show (none chosen: all that are enabled) and its views: the <b>month</b>, the coming <b>weeks</b> as continuous rows, an <b>agenda</b> of the coming days.</p>
					<ul>
						<li><b>An iCal link</b> (<code>https</code> or <code>webcal</code>): most calendar apps publish one. Google's "Secret address in iCal format" is a password: treat it as one. A link that needs a sign-in can use a user name and password, or a token.</li>
						<li><b>A CalDAV server</b> (Nextcloud, Fastmail, iCloud with an app password).</li>
						<li><b>Holidays</b> by country, state or province; no internet needed.</li>
						<li>The <b>Test</b> button says how many events are coming, and warns when a calendar <b>runs out</b> (nothing repeats after its last event, as with a season's fixtures).</li>
					</ul>
					<p><b>Google and Microsoft accounts</b> sign in with an app registration of your own (once per account), entered in an Accounts row; save, then press <b>Connect</b>, which also lists the account's calendars and their IDs (an empty ID is the main calendar).</p>
					<ul>
						<li><b>Google:</b> in the Google Cloud console, make a project, enable the <b>Google Calendar API</b>, and create an <b>OAuth client ID</b> of type <b>Desktop app</b>; copy its ID and secret into the row. <b>Publish</b> the app on the consent screen (one left in "Testing" is signed out after 7 days; Google warns once that it is unverified). After the sign-in your browser lands on a <code>http://localhost/...</code> address that does not load: copy that whole address back into the settings page.</li>
						<li><b>Microsoft:</b> in the Microsoft Entra admin center, register an app, allow <b>public client flows</b>, and add the delegated permissions <b>Calendars.Read</b> and <b>offline_access</b>; copy its application (client) ID into the row (tenant <code>common</code> for a personal or any work account). Connect shows a code: enter it at microsoft.com/devicelogin on any device.</li>
					</ul>
					<p>Delete an account or change its client ID, and it must be connected again.</p>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="display">
				<AccordionHeader>The panel</AccordionHeader>
				<AccordionContent>
					<p><b>Settings, Display</b>: the <b>Display Type</b> and the orientation; each type's own settings appear once it is chosen. Restart after changing the type.</p>
					<p>A color panel has only a few inks, so pages are drawn in those inks and never in tints. <b>Settings, Theme</b> chooses a set of them (<b>Classic</b>, <b>Warm</b>, <b>Cool</b>, <b>Mono</b>, or <b>Custom</b>, an ink for each part) and a white or black page. An ink the panel does not have is replaced by the nearest it has (black on a black-and-white panel), so the same choice works on any panel; the swatches show what the attached panel will show.</p>
					<dl>
						<dt>Inky</dt>
						<dd>A Pimoroni Inky says which board it is. <b>Border Color</b> is the thin frame the picture does not cover; a color the board has no ink for leaves the board's own.</dd>
						<dt>Waveshare</dt>
						<dd>A Waveshare cannot say what it is: choose its <b>Waveshare Model</b>, as Waveshare names its driver (the label on the panel or its box; <code>epd7in3e</code> is the 7.3 inch 7-color one). A 3-color panel whose driver serves both a red and a yellow one (the models ending in <code>bc</code>, and <code>epd1in54c</code>) has a <b>Second Ink</b>.</dd>
						<dt>Mock and Tk</dt>
						<dd>No panel: the pages are saved as pictures in a folder (Mock) or shown in a window (Tk), at the width and height you give, with the <b>Ink Set</b> of the panel they stand in for.</dd>
					</dl>
					<p><b>Rest After a Refresh</b> (60 seconds) is how long the panel rests after each refresh before it is sent another picture; what changes meanwhile is shown together at the next one. A panel that does not answer is not replaced by the mock display: the System page's Device card says why.</p>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="buttons">
				<AccordionHeader>Buttons</AccordionHeader>
				<AccordionContent>
					<p><b>Settings, GPIO</b>: <b>Triggers</b> has a row for each push button, wired between its GPIO (BCM) pin and ground: the pin, chosen from the header's pins (the ones the panel uses are listed as not available, for the display type chosen in Display), and what pressing it does. <b>Toggle</b> stops playback while it plays and starts it when it is stopped; <b>Play</b> only starts, <b>Stop</b> only stops, <b>Next</b> shows the next page. Each of those can be on one button only. A change applies within seconds, no restart. <b>Task</b> shows a Priority Update when the button is pressed: press <b>Set up the task</b> on its row to choose what it shows and for how long, and <b>Run now</b> (after Save) to try it. Without a row, a button does nothing. <b>Buttons, live</b>, under the form, shows each press as it happens: the <b>Pin</b> lines say what the pin did (pressed, held, released: the wiring works) and the <b>Action</b> lines say what the device made of it, or why it did nothing. A press counts when the button is let go: held for a second, it is a long press, which does the row's <b>Long Press</b> (any of the actions but a task; empty, nothing).</p>
					<p><b>Outputs</b>, on the same tab (it and <b>Feedback</b> open from their headings, so <b>Buttons, live</b> is near the top): what the device says back at once, while the panel takes half a minute. Add a row for each piece of hardware: <b>GPIO</b> (an LED wired from its pin through a resistor to ground, or an active buzzer; the Inky Impression has an LED on pin 13, at the top centre edge of the board, and the pin list says so), <b>Haptic</b> (a vibration motor on the I²C bus, such as on the Impression's Qw/ST socket: felt while touching the device, or heard when it is loud enough, like a phone on vibrate) or <b>Audio</b> (its <b>Card</b>: a USB sound stick, the Pi's headphone jack on a Pi 3 B+ or 4, or HDMI, which plays only while a display that plays sound, a receiver or an HDMI audio extractor is connected). A GPIO output's <b>Speed</b> is how long one blink takes (0.2 to 0.8 seconds): every cue speeds up or slows down with it, and its <b>Test</b> plays three blinks at the speed chosen. An output whose hardware is not found is said in Activity, and the rest still work. <b>Feedback</b> says what each output says and when, in a section for each kind (<b>GPIO Feedback</b>, <b>Haptic Feedback</b>, <b>Audio Feedback</b>): a row is an event, an output of that kind and a cue, so what an event does can be in more than one section. A motor answers the buttons and what happens on the device, not Problem or Drawing. <b>Press</b> and <b>Long Press</b> play once, when the button is let go; <b>Held</b> once a button has been held for a second (the cue that letting go is a long press); <b>Problem</b> while every track of the playlist has failed or the device waits to be set up; <b>Drawing</b> while the panel refreshes. <b>Started</b>, <b>Message pushed</b> and <b>Failed</b> play once: when the playlist and the timer tasks start, when a message arrives through the push API, and when a timer task or a playlist page fails (a motor plays them too: one loud enough is heard, like a phone on vibrate). The cues are Off, One, Two, Three, Steady, Slow, Fast and Heartbeat: an LED blinks or stays lit, a motor clicks or buzzes, a sound card plays a tone. One cue plays at a time on an output: a press plays over the others, Held comes before Problem, and Problem before Drawing; an LED keeps a state's cue going while it lasts, a motor or a sound plays it once when it begins. <b>Quiet From</b> and <b>Quiet To</b> (hours, the device's time) keep every output still at night. <b>Test</b> beside a cue plays it on the saved output now, and <b>Buttons, live</b> lists each cue as it starts, and when an LED goes off (<b>Output</b> lines).</p>
					<p>The panel's own pins are refused (Waveshare 8, 10, 11, 17, 18, 24, 25; Inky 8, 10, 11, 17, 22, 27, and 16 and 26 on the 13.3 inch one), as are pins outside 2 to 27 and two rows on one pin. The Inky Impression's four buttons are usually on pins 5, 6, 16 and 24 (A to D); check your board's documentation.</p>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="push">
				<AccordionHeader>Pushing a message from a script</AccordionHeader>
				<AccordionContent>
					<p>A script (Home Assistant, a doorbell, cron) can put a message or a picture on the panel: it is shown over everything for a few minutes, then the playlist is back. Messages wait their turn behind each other and behind the panel's rest after its last refresh. A <b>Message pushed</b> row in Settings, GPIO, Feedback chimes, blinks or buzzes when one arrives.</p>
					<ul>
						<li><b>A token for scripts.</b> A script signs in with the API token, not the device password: on a Raspberry Pi, the setup offers to make one, or <code>~/eink-billboard/deploy/eink-container.sh token new</code> makes it, keeps it and shows it (<code>token show</code> shows it again; elsewhere, <code>--token</code>). The script sends it as <code>Authorization: Bearer &lt;the token&gt;</code>; below, <code>$TOKEN</code> holds it.</li>
						<li><b>A message</b>, drawn in the device's theme (<code>text</code> up to 1000 characters, line breaks kept; <code>title</code> optional, up to 80; <code>minutes</code> 1 to 60, 5 if left out):<br />
							<code data-testid="push-message-example">curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"title":"Doorbell","text":"Someone is at the door","minutes":2}' {{ origin }}/api/display/message</code></li>
						<li><b>A picture</b>, the file itself as the body (PNG, JPEG, GIF or WEBP, at most 10 MB), shown whole on a blurred margin of its own colours:<br />
							<code>curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: image/jpeg" --data-binary @door.jpg "{{ origin }}/api/display/image?title=Door&amp;minutes=2"</code></li>
						<li><b>The answer</b> gives the message's <code>id</code> and <code>startsInSeconds</code>, the least it waits. <code>DELETE {{ origin }}/api/display/message/&lt;id&gt;</code> takes it down, showing or waiting. Twenty may be waiting or showing at once; a title already in use gets <code>(2)</code>, <code>(3)</code>.</li>
						<li>Every route is described, and can be tried, at <code>{{ origin }}/api/docs</code> (signed in).</li>
					</ul>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="kept">
				<AccordionHeader>Kept downloads and answers</AccordionHeader>
				<AccordionContent>
					<p>Sources keep what they download, shared by every task that uses them, so a picture or a feed is not fetched again for each one and a free plan's quota goes a long way. The settings are each data source's:</p>
					<ul>
						<li><b>Keep Downloads</b> and <b>Keep Feeds</b> (hours): the longest a picture or feed is kept before it is asked for again (0 keeps nothing). A site can ask for less, never for more. Asking again sends what was kept, so an unchanged picture is not downloaded twice; when the site does not answer, the old one is shown.</li>
						<li><b>Downloads Pool Size</b> (MB): the most disk it may use; the download used longest ago goes first. <b>Forget Unused Downloads After</b> (days) removes what nobody uses (0: never).</li>
						<li>Answers are kept the same way: OpenWeatherMap's current weather and forecast, each calendar (15 minutes), Comic Vine's searches and issues, Thunderforest's maps.</li>
						<li>A Slide Show keeps its list of a feed or folder between visits; <b>Forget Unused Lists After</b> (days) in its settings removes the list of a track you deleted.</li>
					</ul>
					<p>The System page's Storage card shows how much each source keeps; none of it is in a backup.</p>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="safe">
				<AccordionHeader>Keeping it safe</AccordionHeader>
				<AccordionContent>
					<ul>
						<li>A new device asks for a <b>setup code</b> (in its log and on the panel) and then your own password. Change it from the System page's <i class="mi mi-key" aria-hidden="true"></i> button.</li>
						<li><b>HTTPS</b> keeps the password and the settings private on the way to the Pi: on the Pi, <code>deploy/eink-container.sh ssl on</code> (the device's own certificate: the browser warns the first time; compare the fingerprint in the app's log, then accept it) or <code>ssl on cert.pem key.pem</code> with a certificate of your own. <code>ssl off</code> goes back to plain HTTP.</li>
						<li><b>Back up</b> from the System page before an update or a move. The file holds the settings (with their keys), playlists, timer tasks and calendar sign-ins, never the device password, and is locked with a passphrase of its own (12 characters or more, not the device password), which is kept nowhere: if you lose it the file cannot be opened.</li>
						<li><b>Restore</b> first shows what would change, file by file; nothing is written until you apply it, and nothing is ever deleted. A backup from an older version is brought up to date; one from a newer version is refused.</li>
					</ul>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="wrong">
				<AccordionHeader>When something is wrong</AccordionHeader>
				<AccordionContent>
					<ul>
						<li>The <b>System</b> page says which part did not start, lists the latest problems, and its <b>Activity</b> panel says what each task is doing, in plain words.</li>
						<li>A track that fails shows an error page on the panel with the reason. After <b>Failures Before a Track Stops Running</b> (Settings, System; 3 by default) it is struck out: its slot shows the error page and it is tried again after <b>First Retry of a Struck-Out Track</b> (60 seconds), the wait doubling up to <b>Longest Wait Between Retries</b>. A missing key or a wrong setting strikes it out at once; changing the playlist tries it again. A page that needs more memory than the device has (it ran out twice) strikes out at once too and is tried again only every 6 hours. <b>Test</b> buttons on addresses and keys say what is wrong before you save.</li>
						<li>The panel is blank or old? Check the System page's Device card and the Activity panel, then the device's log.</li>
						<li>On a Raspberry Pi, the helper script has <code>update</code> (get the newest version, downloaded: nothing is built on the Pi, and an image GitHub did not sign for that version is not used; on a board with less than 1 GB of memory the app is stopped meanwhile, and the panel keeps its picture), <code>logs</code> and <code>check</code>. An update that is much slower and fills much more of the disk than it should may be Podman keeping images the slow way: <code>check</code> says so, and <code>storage</code> changes it (it asks first, and keeps your data). A Pi follows the <b>stable</b> releases; <code>update --insider</code> follows every change instead, a few minutes after it is made, and <code>update --stable</code> goes back to the releases (it asks first when that is an older version). The header shows this page's version and build, <b>{{ version }} ({{ commit }})</b> (click it for About); the System page says if the device runs a different build (reload the page after an update).</li>
					</ul>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="more">
				<AccordionHeader>More</AccordionHeader>
				<AccordionContent>
					<ul class="links">
						<li><a href="https://github.com/escape-llc/eink-billboard#readme" target="_blank" rel="noopener noreferrer">Setting up a Raspberry Pi (the readme)</a></li>
						<li><a href="https://github.com/escape-llc/eink-billboard/blob/master/docs/pi-commands.md" target="_blank" rel="noopener noreferrer">The Pi's commands</a></li>
						<li><a href="https://github.com/escape-llc/eink-billboard/issues" target="_blank" rel="noopener noreferrer">Report a problem or ask for something</a></li>
						<li><a href="https://github.com/escape-llc/eink-billboard/discussions" target="_blank" rel="noopener noreferrer">Discussions</a></li>
					</ul>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="about" data-testid="help-about">
				<AccordionHeader>About</AccordionHeader>
				<AccordionContent>
					<div class="about">
						<img class="about-logo" :src="logo" alt="" />
						<p><b>eInk Billboard</b> by eScape Technology LLC, {{ version }} ({{ commit }})</p>
						<ul class="links">
							<li><a href="https://escape-technology-llc.com/mobile/index.php/category/medialab/" target="_blank" rel="noopener noreferrer">Blog</a></li>
						</ul>
						<a href="https://www.paypal.com/donate/?hosted_button_id=G8P9TW4QT6C3U" target="_blank" rel="noopener noreferrer" data-testid="donate">
							<img class="about-donate" :src="donate" alt="Donate with PayPal" />
						</a>
					</div>
				</AccordionContent>
			</AccordionPanel>

			<AccordionPanel value="credits">
				<AccordionHeader>Credits</AccordionHeader>
				<AccordionContent>
					<CreditsList :active="open.includes('credits')" />
				</AccordionContent>
			</AccordionPanel>
		</Accordion>
	</Drawer>
</template>
<script setup lang="ts">
/** The Help drawer: a short guide, opened from the toolbar's help button. It slides out over the page, so the page under it keeps its place. */
import { nextTick, ref, watch } from "vue"
import { Accordion, AccordionContent, AccordionHeader, AccordionPanel, Drawer } from "primevue"
import CreditsList from "./CreditsList.vue"
import logo from "../assets/logo.svg"
import donate from "../assets/btn_donateCC_LG.gif"

/** `section`: the section to open and show when the drawer opens (the header's version label opens About); none leaves the sections as they were */
const props = defineProps<{ visible: boolean, section?: string | null }>()
const emit = defineEmits<{ (e: "update:visible", value: boolean): void }>()
/** the open sections: the credits are asked for when theirs is first opened */
const open = ref<string[]>(["start"])
const version = `v${__APP_VERSION__}`
const commit = __APP_COMMIT__
/** where the web app is open: the device the push examples are sent to */
const origin = window.location.origin
watch(() => [props.visible, props.section] as const, async ([visible, section]) => {
	if (!visible || !section) return
	if (!open.value.includes(section)) open.value = [...open.value, section]
	// the section may be far down the drawer: bring its header into view once the drawer is there
	await nextTick()
	document.querySelector(`[data-testid="help-${section}"]`)?.scrollIntoView({ block: "start" })
}, { immediate: true })
</script>
<style scoped>
.intro {
	margin: 0 0 .75rem 0;
}
ol, ul {
	margin: 0;
	padding-left: 1.25rem;
	display: flex;
	flex-direction: column;
	gap: .4rem;
}
p {
	margin: 0 0 .5rem 0;
}
dl {
	margin: 0;
	display: flex;
	flex-direction: column;
	gap: .25rem;
}
dt {
	font-weight: bold;
	margin-top: .35rem;
}
dd {
	margin: 0;
	color: var(--p-text-muted-color);
}
code {
	background: var(--p-content-hover-background);
	padding: 0 .25rem;
	border-radius: .25rem;
}
.links a {
	color: var(--p-primary-color);
}
.about {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: .5rem;
	text-align: center;
}
.about-logo {
	max-height: 8rem;
	max-width: 100%;
}
.about-donate {
	max-width: 100%;
}
</style>
