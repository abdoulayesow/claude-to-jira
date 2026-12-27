# AgriConnect Guinea — Project Context

## Product Vision
AgriConnect is a mobile marketplace connecting rural farmers in Guinea directly to urban buyers (restaurants, hotels, markets) in Conakry, eliminating costly intermediaries and ensuring fair prices through mobile money payments.

## Country Context: Guinea
- **Population**: ~14 million, 60% rural
- **Financial inclusion**: 15% (among lowest in West Africa)
- **Agriculture**: 20% of GDP, employs 70%+ of workforce
- **Mobile money**: Orange Money and MTN Mobile Money dominant
- **Connectivity**: Limited in rural areas (2G/3G), improving with Simandou 2040 project (12,000km fiber)
- **Literacy rate**: ~40% (adult), lower in rural areas
- **Languages**: French (official), Soussou, Pular, Malinké

## Technical Stack
- **Mobile**: React Native (iOS + Android), offline-first architecture
- **Backend**: Node.js + MongoDB
- **Payments**: Orange Money API, MTN Mobile Money API
- **Notifications**: SMS fallback (Twilio) for areas without data
- **Languages**: French + Soussou (MVP), Pular and Malinké (v2)
- **Infrastructure**: Offline-first with sync-when-online pattern

## Team (Distributed)
- **Product Owner** — Conakry, Guinea
- **Developer 1** — Conakry, Guinea
- **Developer 2** — Abidjan, Côte d'Ivoire
- **Developer 3** — Dakar, Sénégal
- **UX Designer** — Dakar, Sénégal
- **Business Analyst** — Abidjan, Côte d'Ivoire

## Timeline
- **MVP**: 3 months
- **Sprint length**: 2 weeks
- **Target launch**: Conakry + Kindia region

## Key Personas
1. **Mamadou** — Rice farmer, Kindia region, 45 years old, basic Android smartphone, limited literacy, uses Orange Money for remittances, frustrated by intermediaries taking 40% margin
2. **Fatoumata** — Restaurant owner, Conakry, 35 years old, mid-range smartphone, uses WhatsApp and Orange Money daily, wants reliable supply of fresh local produce
3. **Ibrahima** — Truck driver/transporter, 40 years old, routes between Kindia and Conakry, owns a smartphone, wants to fill his truck on return trips

## Key Constraints
- Offline-first (rural areas have intermittent connectivity)
- Low literacy UX (voice input, visual icons, minimal text)
- Low bandwidth (compressed images, minimal data transfer)
- Mobile money integration (no bank accounts)
- SMS fallback for notifications
- Multi-language support
- Trust building (farmers skeptical of digital platforms)

## Competition
- Informal intermediary networks (current system, 30-40% margins)
- Some regional agritech: TOLBI (Senegal), WeFly Agri (Côte d'Ivoire)
- No dominant player in Guinea specifically
