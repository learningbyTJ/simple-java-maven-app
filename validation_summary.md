# Validation Summary

**Status:** passing build

## Java versions
- Source: Java 8 (no explicit level in pom.xml; Maven 3.8.4 default compiler plugin 3.1 -> source/target 1.5, buildable only on JDK 8; CI image `maven:3-alpine` = OpenJDK 8). Corretto 8 support ends 2030-12 (Oracle Premier ended 2022-03, Extended 2030-12).
- Target: Java 25 (latest LTS). Corretto 25 support ends 2032-10 (Oracle Premier 2030-09, Extended 2033-09).
- Not an AWS Lambda project (no Lambda runtime identifiers).

## Changes
- `pom.xml`: `maven.compiler.release=25`, `project.build.sourceEncoding=UTF-8`, `maven-compiler-plugin` 3.16.0, `junit:junit` 4.11 -> 4.13.2 (fixes CVE-2020-15250).
- `jenkins/Jenkinsfile`: Docker image `maven:3-alpine` -> `maven:3.9-amazoncorretto-25`.

## Verification
- Baseline (JDK 8, `mvn -B verify`): 2 tests executed, 2 passed (`com.mycompany.app.AppTest.testAppMain`, `testAppConstructor`).
- Target (JDK 25, `mvn -B clean verify`): BUILD SUCCESS; same 2 test identities executed and passed; class file major version 69; `java -jar target/my-app-1.0-SNAPSHOT.jar` prints `Hello World!`.

## Breaking changes
none (artifact now requires a Java 25+ runtime).

## Skipped updates
- Groups 2-5 (Jakarta, DB/ORM, core libraries, Spring) not applicable: no such dependencies present.
- `maven-jar-plugin` 3.0.2 retained: works on JDK 25, no known CVEs; no upgrade required for compatibility.
- No Maven wrapper in the repository, so none was updated.

## Jackson
Not used (module `my-app` has no Jackson dependency).

## Spring Boot 4 follow-up
Not applicable (no Spring in the project).

## Findings addressed
- 01MB0Q1P2M9CGY0HCK41VTN1B5: resolved (explicit release 25, compiler plugin 3.16.0, CI image on Corretto 25).
- 01MAKGX3204AXNMG1AQ8S38P5S: resolved (same changes).

## Environment prerequisites
- Amazon Corretto 8 (baseline) and Amazon Corretto 25 (target), preinstalled under `/usr/lib/jvm`.
- Apache Maven 3.6.3+ (host has 3.8.4). On JDK 25 the host Maven 3.8.4 prints `sun.misc.Unsafe`/native-access warnings from its own bundled libraries (Guice, Jansi); these do not come from project dependencies. Maven 3.9.x (as in the CI image) is recommended.
