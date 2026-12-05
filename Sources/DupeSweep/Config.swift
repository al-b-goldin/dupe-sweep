import Foundation

enum Config {
    static let appName = "Dupe Sweep"
    static let version = "1.0"
    /// The App Store build leaves out every tip link: Apple allows tips only through its own in-app purchase (guideline 3.1.1).
    #if APPSTORE
    static let showsTips = false
    static let coffeeURL = URL(string: "https://www.albgoldin.com/")!   // never shown
    #else
    static let showsTips = true
    static let coffeeURL = URL(string: "https://buymeacoffee.com/albgoldin")!
    #endif
    static let websiteURL = URL(string: "https://www.albgoldin.com/")!
}
